from __future__ import annotations

from typing import Any

from fivcplayground.plays.durable import PlayPythonDurableRuntime


class PlayTemporalRuntime(PlayPythonDurableRuntime):
    """Optional Temporal adapter entry point.

    The SDK is intentionally imported lazily so the base package remains
    installable without Temporal.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        try:
            import temporalio  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "missing_optional_dependency: install fivcplayground[temporal]"
            ) from exc
        super().__init__(*args, **kwargs)
