from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from fivcplayground.plays.types.errors import PlayTemplateError

_PLACEHOLDER = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
_EXACT_PLACEHOLDER = re.compile(r"^\{\{\s*([^{}]+?)\s*\}\}$")
_OPEN_LITERAL = "\u0000PLAY_OPEN\u0000"
_CLOSE_LITERAL = "\u0000PLAY_CLOSE\u0000"


def resolve_play_path(document: dict[str, Any], path: str) -> tuple[bool, Any]:
    """Resolve a dot-separated Play path without coercing its JSON value."""
    if not isinstance(path, str) or not path:
        return False, None
    current: Any = document
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return False, None
        current = current[part]
    return True, current


def _prepare_escapes(value: str) -> str:
    return value.replace("{{{{", _OPEN_LITERAL).replace("}}}}", _CLOSE_LITERAL)


def _restore_escapes(value: str) -> str:
    return value.replace(_OPEN_LITERAL, "{{").replace(_CLOSE_LITERAL, "}}")


def _scalar_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if value is None or isinstance(value, (bool, int, float)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    raise PlayTemplateError(
        "template_type_mismatch",
        "Objects and arrays cannot be embedded inside a string.",
    )


def render_play_value(value: Any, inputs: dict[str, Any]) -> Any:
    """Render Play placeholders while preserving exact JSON placeholder types."""
    if not isinstance(value, str):
        if isinstance(value, list):
            return [render_play_value(item, inputs) for item in value]
        if isinstance(value, dict):
            return {key: render_play_value(item, inputs) for key, item in value.items()}
        return value

    prepared = _prepare_escapes(value)
    exact = _EXACT_PLACEHOLDER.fullmatch(prepared)
    if exact:
        found, resolved = resolve_play_path(inputs, exact.group(1).strip())
        if not found:
            raise PlayTemplateError(
                "missing_template_input",
                f"Template path '{exact.group(1).strip()}' is missing.",
            )
        return resolved

    def replace(match: re.Match[str]) -> str:
        path = match.group(1).strip()
        found, resolved = resolve_play_path(inputs, path)
        if not found:
            raise PlayTemplateError(
                "missing_template_input",
                f"Template path '{path}' is missing.",
            )
        return _scalar_text(resolved)

    return _restore_escapes(_PLACEHOLDER.sub(replace, prepared))


def _render_url(value: str, inputs: dict[str, Any]) -> str:
    prepared = _prepare_escapes(value)

    def replace(match: re.Match[str]) -> str:
        found, resolved = resolve_play_path(inputs, match.group(1).strip())
        if not found or isinstance(resolved, (dict, list)):
            raise PlayTemplateError(
                "template_type_mismatch",
                "URL placeholders must resolve to scalar values.",
            )
        return quote(_scalar_text(resolved), safe="")

    return _restore_escapes(_PLACEHOLDER.sub(replace, prepared))


def render_play_mapping(value: Any, inputs: dict[str, Any], *, field_kind: str) -> Any:
    """Render a JSON mapping using field-specific URL/body/query rules."""
    if field_kind == "url":
        if not isinstance(value, str):
            raise PlayTemplateError("template_type_mismatch", "URL must be a string.")
        return _render_url(value, inputs)
    if isinstance(value, dict):
        return {
            key: render_play_mapping(item, inputs, field_kind=field_kind)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [
            render_play_mapping(item, inputs, field_kind=field_kind) for item in value
        ]
    return render_play_value(value, inputs)
