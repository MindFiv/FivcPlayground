from __future__ import annotations

from datetime import datetime
from typing import Any

from fivcplayground.plays.templates import resolve_play_path
from fivcplayground.plays.types import (
    PlayCondition,
    PlayDefinition,
    PlayError,
    PlayResult,
    PlayRun,
)

_TERMINAL_SCENE_STATES = {
    "succeeded",
    "failed",
    "skipped",
    "blocked",
    "cancelled",
    "timed_out",
}
_FAILED_SCENE_STATES = {"failed", "blocked", "cancelled", "timed_out"}


class PlayScheduler:
    """Pure Play state machine; execution adapters own I/O and task lifecycles."""

    def __init__(self, definition: PlayDefinition, run: PlayRun) -> None:
        self.definition = definition
        self.run = run
        self._cue_results: dict[int, str] = {}

    def _incoming(self, scene_id: str):
        return [
            (index, cue)
            for index, cue in enumerate(self.definition.cues)
            if cue.to_scene == scene_id
        ]

    def _condition_matches(self, condition: PlayCondition | None) -> bool:
        if condition is None:
            return True
        document = {
            "input": self.run.input,
            "results": {
                scene_id: result.model_dump(mode="python")
                for scene_id, result in self.run.results.items()
            },
        }
        found, actual = resolve_play_path(document, condition.path)
        if condition.op == "exists":
            return found and actual is not None
        if condition.op == "not_exists":
            return not found or actual is None
        if not found:
            return False
        expected = condition.value
        if condition.op == "eq":
            return actual == expected
        if condition.op == "neq":
            return actual != expected
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return False
        if not isinstance(expected, (int, float)) or isinstance(expected, bool):
            return False
        return {
            "gt": actual > expected,
            "gte": actual >= expected,
            "lt": actual < expected,
            "lte": actual <= expected,
        }[condition.op]

    def _refresh_control_states(self) -> None:
        for scene in self.definition.scenes:
            scene_run = self.run.scenes[scene.id]
            if scene_run.status not in {"pending", "ready"}:
                continue
            incoming = self._incoming(scene.id)
            if not incoming:
                scene_run.status = "ready"
                continue
            resolved = True
            fired = False
            blocked = False
            for index, cue in incoming:
                source_state = self.run.scenes[cue.from_scene].status
                if source_state in {"pending", "ready", "running"}:
                    resolved = False
                    continue
                if source_state in _FAILED_SCENE_STATES:
                    blocked = True
                    self._cue_results[index] = "blocked"
                    continue
                if source_state == "skipped":
                    self._cue_results[index] = "skipped"
                    continue
                result = "fired" if self._condition_matches(cue.when) else "skipped"
                self._cue_results[index] = result
                fired = fired or result == "fired"
            if not resolved:
                continue
            if blocked:
                scene_run.status = "blocked"
            elif fired:
                scene_run.status = "ready"
            else:
                scene_run.status = "skipped"

    def ready_scenes(self) -> list[str]:
        self._refresh_control_states()
        if self.run.status != "running":
            return []
        running_count = sum(
            scene_run.status == "running" for scene_run in self.run.scenes.values()
        )
        slots = max(0, self.definition.limits.max_parallel - running_count)
        if slots == 0:
            return []
        return [
            scene.id
            for scene in self.definition.scenes
            if self.run.scenes[scene.id].status == "ready"
        ][:slots]

    def start_scene(self, scene_id: str, inputs: dict[str, Any]) -> None:
        if scene_id not in self.run.scenes:
            raise KeyError(scene_id)
        if scene_id not in self.ready_scenes():
            raise ValueError(f"Scene '{scene_id}' is not ready.")
        scene_run = self.run.scenes[scene_id]
        scene_run.status = "running"
        scene_run.attempts += 1
        scene_run.resolved_inputs = inputs
        scene_run.started_at = datetime.now()
        self.run.revision += 1

    def finish_scene(
        self,
        scene_id: str,
        result: PlayResult | None,
        error: PlayError | dict[str, Any] | None,
    ) -> None:
        scene_run = self.run.scenes[scene_id]
        if scene_run.status != "running":
            raise ValueError(f"Scene '{scene_id}' is not running.")
        scene_run.finished_at = datetime.now()
        if error is None:
            if result is None:
                raise ValueError("Successful scene requires a result.")
            scene_run.status = "succeeded"
            scene_run.error = None
            self.run.results[scene_id] = result
            self.run.revision += 1
            self._refresh_control_states()
            if all(
                item.status in _TERMINAL_SCENE_STATES
                for item in self.run.scenes.values()
            ) and not any(
                item.status in _FAILED_SCENE_STATES for item in self.run.scenes.values()
            ):
                self.run.status = "succeeded"
                self.run.finished_at = datetime.now()
            return

        scene_run.error = (
            error if isinstance(error, PlayError) else PlayError.model_validate(error)
        )
        definition_scene = next(
            scene for scene in self.definition.scenes if scene.id == scene_id
        )
        if scene_run.attempts < definition_scene.retry.max_attempts:
            scene_run.status = "ready"
            self.run.revision += 1
            return
        scene_run.status = "failed"
        self.run.status = "failed"
        self.run.error = scene_run.error
        self._fail_fast()
        self.run.finished_at = datetime.now()
        self.run.revision += 1

    def _fail_fast(self) -> None:
        for scene_run in self.run.scenes.values():
            if scene_run.status == "running":
                scene_run.status = "cancelled"
                scene_run.finished_at = datetime.now()
            elif scene_run.status in {"pending", "ready"}:
                scene_run.status = "blocked"

    def cancel(self, reason: PlayError) -> list[str]:
        cancelled: list[str] = []
        for scene_id, scene_run in self.run.scenes.items():
            if scene_run.status == "running":
                scene_run.status = "cancelled"
                scene_run.finished_at = datetime.now()
                cancelled.append(scene_id)
            elif scene_run.status in {"pending", "ready"}:
                scene_run.status = "blocked"
        self.run.status = "cancelled"
        self.run.error = reason
        self.run.finished_at = datetime.now()
        self.run.revision += 1
        return cancelled

    def is_terminal(self) -> bool:
        return self.run.status in {"succeeded", "failed", "cancelled", "timed_out"}
