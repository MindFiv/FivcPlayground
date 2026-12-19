from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from fivcplayground.plays.types.execution import PlayRunHandle
from fivcplayground.plays.types.base import PlayDefinition, PlayResult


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
