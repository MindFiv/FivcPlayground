from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fivcplayground.plays.types.errors import PlayValidationIssue
from fivcplayground.plays.types import PlayDefinition


class PlayBindingSet:
    """Host-owned logical capability bindings for a Play definition."""

    def __init__(
        self,
        *,
        agents: dict[str, Any] | None = None,
        builtins: dict[str, Callable[..., Any] | Any] | None = None,
    ) -> None:
        self.agents = agents or {}
        self.builtins = builtins or {}

    def resolve_agent(self, ref: str) -> Any:
        return self.agents.get(ref)

    def resolve_builtin(self, ref: str) -> Any:
        return self.builtins.get(ref)

    def check(self, definition: PlayDefinition) -> list[PlayValidationIssue]:
        issues: list[PlayValidationIssue] = []
        for index, scene in enumerate(definition.scenes):
            if scene.type not in {"agent", "builtin"}:
                continue
            ref = scene.config.get("ref")
            path = f"scenes.{scene.id}.config.ref"
            if not isinstance(ref, str) or not ref:
                issues.append(
                    PlayValidationIssue(
                        code="missing_capability",
                        path=path,
                        message="Scene requires a logical capability reference.",
                        details={"required": ref, "scene_index": index},
                    )
                )
                continue
            available = (
                self.resolve_agent(ref)
                if scene.type == "agent"
                else self.resolve_builtin(ref)
            )
            if available is None:
                issues.append(
                    PlayValidationIssue(
                        code="missing_capability",
                        path=path,
                        message=f"Capability '{ref}' is not available.",
                        details={
                            "required": ref,
                            "kind": scene.type,
                            "adapter": "python",
                        },
                    )
                )
        return issues
