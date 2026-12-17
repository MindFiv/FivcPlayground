from __future__ import annotations

from typing import Any, Awaitable, Callable, Protocol

from fivcplayground.plays.types import PlayDefinition, PlayError, PlayResult, PlayRun, PlayScene


class PlaySceneExecutor(Protocol):
    async def execute_async(
        self, scene: PlayScene, inputs: dict[str, Any], attempt: int
    ) -> PlayResult: ...


class PlayRunHandle(Protocol):
    id: str

    async def wait_async(self) -> PlayRun: ...
    async def get_async(self) -> PlayRun: ...
    async def cancel_async(self, reason: str | None = None) -> None: ...


class PlayRuntime(Protocol):
    async def start_async(
        self,
        definition: PlayDefinition | dict[str, Any],
        input: dict[str, Any],
        *,
        run_id: str | None = None,
    ) -> PlayRunHandle: ...

    async def attach_async(self, run_id: str) -> PlayRunHandle: ...


PlaySceneCallback = Callable[
    [PlayScene, dict[str, Any], int], PlayResult | Awaitable[PlayResult]
]


def play_error(code: str, message: str, *, retryable: bool = False) -> PlayError:
    return PlayError(code=code, message=message, retryable=retryable)
