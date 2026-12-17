from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from fivcplayground.plays.types import PlayDefinition


class PlayValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    path: str
    message: str
    details: dict[str, Any] = {}


class PlayTemplateError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)
