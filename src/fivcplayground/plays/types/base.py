from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

JsonValue: TypeAlias = Any


class PlayModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlaySchema(PlayModel):
    json_schema: dict[str, JsonValue] | None = None
    required: bool = True


class PlayRetry(PlayModel):
    max_attempts: int = Field(default=1, ge=1)
    delay_seconds: float = Field(default=0, ge=0)
    idempotent: bool = False


class PlayLimits(PlayModel):
    max_parallel: int = Field(default=4, ge=1)
    timeout_seconds: float | None = Field(default=None, gt=0)
    max_result_bytes: int = Field(default=1_000_000, ge=1)


class PlayCondition(PlayModel):
    path: str
    op: Literal["eq", "neq", "gt", "gte", "lt", "lte", "exists", "not_exists"]
    value: JsonValue | None = None


class PlayCue(PlayModel):
    from_scene: str
    to_scene: str
    when: PlayCondition | None = None


class PlayScene(PlayModel):
    id: str
    type: Literal["agent", "builtin", "http"]
    inputs: dict[str, str] = Field(default_factory=dict)
    config: dict[str, JsonValue] = Field(default_factory=dict)
    retry: PlayRetry = Field(default_factory=PlayRetry)


class PlayDefinition(PlayModel):
    format: Literal["play/v1"]
    id: str
    version: int | None = Field(default=None, ge=1)
    description: str | None = None
    inputs: dict[str, PlaySchema] = Field(default_factory=dict)
    scenes: list[PlayScene] = Field(min_length=1)
    cues: list[PlayCue] = Field(default_factory=list)
    outputs: dict[str, str] | None = None
    limits: PlayLimits = Field(default_factory=PlayLimits)


class PlayArtifactRef(PlayModel):
    uri: str
    media_type: str | None = None
    size: int | None = Field(default=None, ge=0)
    digest: str | None = None


class PlayResult(PlayModel):
    text: str | None = None
    value: JsonValue | None = None
    artifacts: list[PlayArtifactRef] = Field(default_factory=list)
    meta: dict[str, JsonValue] = Field(default_factory=dict)


class PlayError(PlayModel):
    code: str
    message: str
    retryable: bool = False
    details: dict[str, JsonValue] = Field(default_factory=dict)


class PlaySceneRun(PlayModel):
    status: Literal[
        "pending",
        "ready",
        "running",
        "succeeded",
        "failed",
        "skipped",
        "blocked",
        "cancelled",
        "timed_out",
    ]
    attempts: int = Field(default=0, ge=0)
    resolved_inputs: dict[str, JsonValue] | None = None
    error: PlayError | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class PlayRun(PlayModel):
    id: str
    definition_id: str
    definition_version: int | None = Field(default=None, ge=1)
    input: dict[str, JsonValue] = Field(default_factory=dict)
    input_digest: str
    status: Literal["running", "succeeded", "failed", "cancelled", "timed_out"]
    scenes: dict[str, PlaySceneRun] = Field(default_factory=dict)
    results: dict[str, PlayResult] = Field(default_factory=dict)
    error: PlayError | None = None
    started_at: datetime
    finished_at: datetime | None = None
    revision: int = Field(default=0, ge=0)


class PlayPatch(PlayModel):
    id: str
    target_definition_id: str
    base_version: int | None = Field(default=None, ge=1)
    base_digest: str
    operations: list[dict[str, JsonValue]] = Field(min_length=1)
    hypothesis: str
    evidence_run_ids: list[str] = Field(min_length=1)
    status: Literal["proposed", "approved", "rejected", "applied", "stale"]
    reviewer: str | None = None
    review_note: str | None = None
    applied_version: int | None = Field(default=None, ge=1)
