from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from fivcplayground.plays.execution import PlayRunHandle, PlayRuntime
from fivcplayground.plays.types import PlayDefinition, PlayError, PlayResult


class PlayDurableCheckpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    scene_id: str
    attempt: int = Field(ge=1)
    idempotency_key: str
    status: str
    result: PlayResult | None = None


class PlayDurableEngine(Protocol):
    async def start_async(
        self,
        definition: PlayDefinition | dict[str, Any],
        input: dict[str, Any],
        run_id: str | None = None,
    ) -> PlayRunHandle: ...

    async def attach_async(self, run_id: str) -> PlayRunHandle: ...

    async def take_over_async(self, run_id: str) -> None: ...


def build_play_idempotency_key(run_id: str, scene_id: str, attempt: int) -> str:
    return f"play:{run_id}:{scene_id}:{attempt}"


def play_unknown_side_effect_error(message: str) -> PlayError:
    return PlayError(code="side_effect_unknown", message=message, retryable=True)


class PlayDurableRunHandle:
    def __init__(self, handle: PlayRunHandle) -> None:
        self._handle = handle

    @property
    def id(self) -> str:
        return self._handle.id

    async def wait_async(self):
        return await self._handle.wait_async()

    async def get_async(self):
        return await self._handle.get_async()

    async def cancel_async(self, reason: str | None = None) -> None:
        await self._handle.cancel_async(reason)

    async def take_over_async(self) -> None:
        method = getattr(self._handle, "take_over_async", None)
        if method is None:
            raise RuntimeError("Durable engine handle does not support takeover.")
        await method()


class PlayPythonDurableRuntime:
    """Portable runtime seam for a durable engine such as Temporal."""

    def __init__(self, engine: PlayDurableEngine) -> None:
        self.engine = engine

    async def start_async(
        self,
        definition: PlayDefinition | dict[str, Any],
        input: dict[str, Any],
        *,
        run_id: str | None = None,
    ) -> PlayDurableRunHandle:
        handle = await self.engine.start_async(definition, input, run_id)
        return PlayDurableRunHandle(handle)

    async def attach_async(self, run_id: str) -> PlayDurableRunHandle:
        handle = await self.engine.attach_async(run_id)
        return PlayDurableRunHandle(handle)
