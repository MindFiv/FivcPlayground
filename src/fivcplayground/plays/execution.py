"""Execution helpers and compatibility exports for Play runtime contracts."""

from fivcplayground.plays.types import (
    PlayDefinition,
    PlayError,
    PlayResult,
    PlayRun,
    PlayScene,
)
from fivcplayground.plays.types.execution import (
    PlayRunHandle,
    PlayRuntime,
    PlaySceneCallback,
    PlaySceneExecutor,
)

__all__ = [
    "PlayDefinition",
    "PlayError",
    "PlayResult",
    "PlayRun",
    "PlayScene",
    "PlayRunHandle",
    "PlayRuntime",
    "PlaySceneCallback",
    "PlaySceneExecutor",
    "play_error",
]


def play_error(code: str, message: str, *, retryable: bool = False) -> PlayError:
    return PlayError(code=code, message=message, retryable=retryable)
