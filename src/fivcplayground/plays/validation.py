from __future__ import annotations

from collections import defaultdict, deque
from graphlib import TopologicalSorter
from typing import Iterable

from fivcplayground.plays.bindings import PlayBindingSet
from fivcplayground.plays.types.errors import PlayValidationIssue
from fivcplayground.plays.types import PlayDefinition


def _issue(code: str, path: str, message: str, **details) -> PlayValidationIssue:
    return PlayValidationIssue(code=code, path=path, message=message, details=details)


def _path_scene_id(path: str) -> str | None:
    parts = path.split(".")
    if len(parts) >= 2 and parts[0] == "results":
        return parts[1]
    return None


def _scene_ancestors(
    scene_ids: Iterable[str], edges: dict[str, set[str]]
) -> dict[str, set[str]]:
    reverse: dict[str, set[str]] = defaultdict(set)
    for source, targets in edges.items():
        for target in targets:
            reverse[target].add(source)
    result: dict[str, set[str]] = {}
    for scene_id in scene_ids:
        seen: set[str] = set()
        queue = deque(reverse.get(scene_id, set()))
        while queue:
            source = queue.popleft()
            if source in seen:
                continue
            seen.add(source)
            queue.extend(reverse.get(source, set()))
        result[scene_id] = seen
    return result


def _validate_path(
    path: str,
    *,
    scene_id: str | None,
    scene_ids: set[str],
    ancestors: dict[str, set[str]],
    path_label: str,
) -> list[PlayValidationIssue]:
    parts = path.split(".")
    if not parts or parts[0] == "input":
        if parts[0] != "input" or len(parts) < 2:
            return [_issue("invalid_path", path_label, f"Invalid input path '{path}'.")]
        return []
    source = _path_scene_id(path)
    if parts[0] != "results" or source is None or source not in scene_ids:
        return [_issue("invalid_path", path_label, f"Unknown data path '{path}'.")]
    if scene_id is not None and source not in ancestors.get(scene_id, set()):
        return [
            _issue(
                "missing_data_edge",
                path_label,
                f"Scene '{scene_id}' cannot read non-predecessor '{source}'.",
                source_scene=source,
                target_scene=scene_id,
            )
        ]
    return []


def validate_play_definition(
    definition: PlayDefinition,
    *,
    bindings: PlayBindingSet | None = None,
) -> list[PlayValidationIssue]:
    issues: list[PlayValidationIssue] = []
    scene_ids = [scene.id for scene in definition.scenes]
    unique_scene_ids = set(scene_ids)
    for scene_id in sorted({sid for sid in scene_ids if scene_ids.count(sid) > 1}):
        issues.append(
            _issue(
                "duplicate_scene_id",
                f"scenes.{scene_id}",
                f"Scene ID '{scene_id}' is duplicated.",
            )
        )

    edges: dict[str, set[str]] = {scene_id: set() for scene_id in unique_scene_ids}
    for index, cue in enumerate(definition.cues):
        path = f"cues.{index}"
        if (
            cue.from_scene not in unique_scene_ids
            or cue.to_scene not in unique_scene_ids
        ):
            issues.append(
                _issue("unknown_scene", path, "Cue references an unknown scene.")
            )
            continue
        if cue.from_scene == cue.to_scene:
            issues.append(
                _issue("self_edge", path, "Cue cannot point to the same scene.")
            )
            continue
        edges[cue.from_scene].add(cue.to_scene)

    try:
        list(TopologicalSorter(edges).static_order())
    except CycleError:
        issues.append(_issue("cycle", "cues", "Cue graph contains a cycle."))

    ancestors = _scene_ancestors(unique_scene_ids, edges)
    input_names = set(definition.inputs)
    for scene in definition.scenes:
        for input_name, path in scene.inputs.items():
            path_issues = _validate_path(
                path,
                scene_id=scene.id,
                scene_ids=unique_scene_ids,
                ancestors=ancestors,
                path_label=f"scenes.{scene.id}.inputs.{input_name}",
            )
            issues.extend(path_issues)
            if path.startswith("input.") and path.split(".", 2)[1] not in input_names:
                issues.append(
                    _issue(
                        "unknown_input",
                        f"scenes.{scene.id}.inputs.{input_name}",
                        f"Input path '{path}' is not declared.",
                    )
                )
        if scene.retry.max_attempts > 1 and not scene.retry.idempotent:
            issues.append(
                _issue(
                    "retry_requires_idempotent",
                    f"scenes.{scene.id}.retry",
                    "Retries require idempotent=true.",
                )
            )

    if definition.outputs:
        for output_name, path in definition.outputs.items():
            issues.extend(
                _validate_path(
                    path,
                    scene_id=None,
                    scene_ids=unique_scene_ids,
                    ancestors=ancestors,
                    path_label=f"outputs.{output_name}",
                )
            )

    if bindings is not None:
        issues.extend(bindings.check(definition))
    return issues


try:
    from graphlib import CycleError
except ImportError:  # pragma: no cover
    CycleError = RuntimeError
