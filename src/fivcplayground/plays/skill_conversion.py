from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from fivcplayground.plays.types import PlayDefinition
from fivcplayground.skills.types import SkillConfig


class PlaySkillConversionIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    path: str
    message: str


class PlaySkillDraftResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    definition: PlayDefinition | None = None
    issues: list[PlaySkillConversionIssue] = Field(default_factory=list)


def _issue(code: str, path: str, message: str) -> PlaySkillConversionIssue:
    return PlaySkillConversionIssue(code=code, path=path, message=message)


def _is_potential_task(instructions: str) -> bool:
    text = instructions.strip().lower()
    if len(text) < 40:
        return False
    action_verbs = (
        "extract",
        "classify",
        "summarize",
        "translate",
        "analyze",
        "convert",
        "validate",
        "generate",
    )
    return any(re.search(rf"\b{verb}\b", text) for verb in action_verbs) and any(
        token in text for token in ("input", "provided", "text", "document", "data")
    )


def convert_skill_to_play_draft(
    skill: SkillConfig, *, target_name: str
) -> PlaySkillDraftResult:
    issues: list[PlaySkillConversionIssue] = []
    if skill.path:
        issues.append(
            _issue(
                "external_skill_path",
                "path",
                "External SKILL.md locations require provider-specific loading and are not migrated.",
            )
        )
    if skill.resources:
        issues.append(
            _issue(
                "resources_not_migrated",
                "resources",
                "Skill resources need explicit artifact/capability bindings.",
            )
        )
    if skill.tool_ids:
        issues.append(
            _issue(
                "capability_binding_required",
                "tool_ids",
                "Tool IDs are host-specific; map them to logical capabilities before execution.",
            )
        )
    if not skill.instructions or not _is_potential_task(skill.instructions):
        issues.append(
            _issue(
                "not_executable_skill",
                "instructions",
                "Instructions do not clearly describe a finite task with explicit data input.",
            )
        )
        return PlaySkillDraftResult(definition=None, issues=issues)
    if skill.path:
        return PlaySkillDraftResult(definition=None, issues=issues)

    # The conversion is a draft, not a claim that prose has been fully compiled.
    issues.append(
        _issue(
            "single_agent_draft_only",
            "instructions",
            "The instruction is preserved as one Agent scene; no multi-step DAG was inferred.",
        )
    )
    capabilities = list(skill.tool_ids or [])
    definition = PlayDefinition(
        format="play/v1",
        id=re.sub(r"[^a-z0-9_-]+", "-", skill.id.lower()).strip("-")
        or "converted-skill",
        description=skill.description,
        inputs={"task": {"required": True}},
        scenes=[
            {
                "id": "run_skill",
                "type": "agent",
                "inputs": {"task": "input.task"},
                "config": {
                    "ref": target_name,
                    "query": "{{input.task}}",
                    "system_prompt": skill.instructions,
                    "capabilities": capabilities,
                },
            }
        ],
        outputs={"result": "results.run_skill"},
    )
    return PlaySkillDraftResult(definition=definition, issues=issues)
