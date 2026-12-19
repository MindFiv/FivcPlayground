from __future__ import annotations

import asyncio
import inspect
import json
from datetime import datetime
from hashlib import sha256
from typing import Any
from uuid import uuid4

from fivcplayground.plays.types.execution import PlayRunHandle, PlaySceneCallback
from fivcplayground.plays.types.repositories.base import PlayRunRepository
from fivcplayground.plays.types.repositories.memory import PlayMemoryRunRepository
from fivcplayground.plays.scheduler import PlayScheduler
from fivcplayground.plays.templates import resolve_play_path
from fivcplayground.plays.types import (
    PlayDefinition,
    PlayError,
    PlayResult,
    PlayRun,
    PlayScene,
)
from fivcplayground.plays.validation import validate_play_definition


def _digest(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return sha256(encoded.encode("utf-8")).hexdigest()


def _as_result(value: Any) -> PlayResult:
    if isinstance(value, PlayResult):
        return value
    if isinstance(value, str):
        return PlayResult(text=value)
    return PlayResult(value=value)


class PlayPythonLocalRuntime:
    """Development runtime; execution is process-local and not recoverable."""

    def __init__(
        self,
        *,
        execute_scene: PlaySceneCallback,
        run_repository: PlayRunRepository | None = None,
    ) -> None:
        self.execute_scene = execute_scene
        self.run_repository = run_repository or PlayMemoryRunRepository()
        self._handles: dict[str, PlayLocalRunHandle] = {}

    async def start_async(
        self,
        definition: PlayDefinition | dict[str, Any],
        input: dict[str, Any],
        *,
        run_id: str | None = None,
    ) -> PlayRunHandle:
        if not isinstance(definition, PlayDefinition):
            definition = PlayDefinition.model_validate(definition)
        issues = validate_play_definition(definition)
        if issues:
            summary = "; ".join(f"{issue.code} at {issue.path}" for issue in issues)
            raise ValueError(f"Invalid PlayDefinition: {summary}")
        missing_inputs = [
            name
            for name, schema in definition.inputs.items()
            if schema.required and name not in input
        ]
        if missing_inputs:
            raise ValueError(
                "Missing required Play inputs: " + ", ".join(sorted(missing_inputs))
            )
        run_id = run_id or str(uuid4())
        run = PlayRun(
            id=run_id,
            definition_id=definition.id,
            definition_version=definition.version,
            input=input,
            input_digest=_digest(input),
            status="running",
            scenes={scene.id: {"status": "pending"} for scene in definition.scenes},
            started_at=datetime.now(),
        )
        await self.run_repository.create_async(run)
        handle = PlayLocalRunHandle(self, definition, run)
        self._handles[run_id] = handle
        handle._task = asyncio.create_task(self._run(handle))
        return handle

    async def attach_async(self, run_id: str) -> PlayRunHandle:
        raise NotImplementedError(
            "PlayPythonLocalRuntime is process-local; use PlayPythonDurableRuntime for attach."
        )

    async def _persist(self, run: PlayRun) -> None:
        current = await self.run_repository.get_async(run.id)
        if current is None:
            await self.run_repository.create_async(run)
            return
        run.revision = current.revision
        await self.run_repository.save_async(run, expected_revision=current.revision)
        run.revision = current.revision + 1

    async def _run(self, handle: "PlayLocalRunHandle") -> PlayRun:
        scheduler = PlayScheduler(handle.definition, handle.run)
        await self._persist(handle.run)
        active: dict[str, asyncio.Task] = {}
        try:
            while not scheduler.is_terminal():
                for scene_id in scheduler.ready_scenes():
                    if scene_id in active:
                        continue
                    scene = next(
                        item for item in handle.definition.scenes if item.id == scene_id
                    )
                    inputs, error = self._resolve_scene_inputs(
                        handle.definition, handle.run, scene
                    )
                    scheduler.start_scene(scene_id, inputs or {})
                    if error:
                        scheduler.finish_scene(scene_id, None, error)
                        continue
                    active[scene_id] = asyncio.create_task(
                        self._execute_scene(
                            scene, inputs or {}, handle.run.scenes[scene_id].attempts
                        )
                    )
                await self._persist(handle.run)
                if scheduler.is_terminal():
                    break
                if not active:
                    if all(
                        scene_run.status
                        in {
                            "succeeded",
                            "skipped",
                            "blocked",
                            "failed",
                            "cancelled",
                            "timed_out",
                        }
                        for scene_run in handle.run.scenes.values()
                    ):
                        handle.run.status = "succeeded"
                        handle.run.finished_at = datetime.now()
                        await self._persist(handle.run)
                        break
                    await asyncio.sleep(0)
                    continue
                done, _ = await asyncio.wait(
                    active.values(), return_when=asyncio.FIRST_COMPLETED
                )
                for task in done:
                    scene_id = next(
                        key for key, value in active.items() if value is task
                    )
                    del active[scene_id]
                    try:
                        result, error = task.result()
                    except asyncio.CancelledError:
                        continue
                    scheduler.finish_scene(scene_id, result, error)
                    if error and handle.run.status == "failed":
                        for sibling in active.values():
                            sibling.cancel()
                        if active:
                            await asyncio.gather(
                                *active.values(), return_exceptions=True
                            )
                        active.clear()
                        break
                await self._persist(handle.run)
        except asyncio.CancelledError:
            scheduler.cancel(PlayError(code="cancelled", message="Play was cancelled."))
            for task in active.values():
                task.cancel()
            if active:
                await asyncio.gather(*active.values(), return_exceptions=True)
            await self._persist(handle.run)
        return handle.run

    async def _execute_scene(
        self, scene: PlayScene, inputs: dict[str, Any], attempt: int
    ) -> tuple[PlayResult | None, PlayError | None]:
        if attempt > 1 and scene.retry.delay_seconds:
            await asyncio.sleep(scene.retry.delay_seconds)
        try:
            value = self.execute_scene(scene, inputs, attempt)
            if inspect.isawaitable(value):
                value = await value
            return _as_result(value), None
        except asyncio.TimeoutError:
            return None, PlayError(
                code="timed_out", message="Scene timed out.", retryable=True
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # adapter errors become portable errors
            return None, PlayError(
                code="scene_error", message=str(exc), retryable=False
            )

    @staticmethod
    def _resolve_scene_inputs(
        definition: PlayDefinition, run: PlayRun, scene: PlayScene
    ) -> tuple[dict[str, Any], PlayError | None]:
        document = {
            "input": run.input,
            "results": {
                scene_id: result.model_dump(mode="python")
                for scene_id, result in run.results.items()
            },
        }
        resolved: dict[str, Any] = {}
        for name, path in scene.inputs.items():
            found, value = resolve_play_path(document, path)
            if not found:
                return {}, PlayError(
                    code="missing_input",
                    message=f"Required scene input '{name}' is missing.",
                )
            resolved[name] = value
        return resolved, None


class PlayLocalRunHandle:
    def __init__(
        self,
        runtime: PlayPythonLocalRuntime,
        definition: PlayDefinition,
        run: PlayRun,
    ) -> None:
        self.runtime = runtime
        self.definition = definition
        self.run = run
        self._task: asyncio.Task | None = None

    @property
    def id(self) -> str:
        return self.run.id

    async def wait_async(self) -> PlayRun:
        if self._task:
            await self._task
        return self.run

    async def get_async(self) -> PlayRun:
        stored = await self.runtime.run_repository.get_async(self.id)
        return stored or self.run

    async def cancel_async(self, reason: str | None = None) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await self._task
