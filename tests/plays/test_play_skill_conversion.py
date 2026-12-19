"""Tests for conservative conversion of skills into Play drafts."""

from fivcplayground.plays.skill_conversion import (
    convert_skill_to_play_draft,
)
from fivcplayground.skills.types import SkillConfig


class TestSkillToPlayDraft:
    def test_finite_instruction_skill_becomes_single_agent_draft(self):
        skill = SkillConfig(
            id="extract-contact",
            description="Extract contact information from text",
            instructions="Extract the name and email from the provided input and return JSON.",
            tool_ids=["calculator"],
        )

        result = convert_skill_to_play_draft(skill, target_name="contact-agent")

        assert result.definition is not None
        assert result.definition.scenes[0].type == "agent"
        assert result.definition.scenes[0].config["ref"] == "contact-agent"
        assert result.definition.scenes[0].config["system_prompt"] == skill.instructions
        assert result.definition.scenes[0].config["capabilities"] == ["calculator"]
        assert any(
            issue.code == "capability_binding_required" for issue in result.issues
        )

    def test_external_skill_path_and_resources_are_reported(self):
        skill = SkillConfig(
            id="external",
            description="External workflow instructions",
            path="https://example.test/SKILL.md",
            resources={"guide": "content"},
        )

        result = convert_skill_to_play_draft(skill, target_name="agent")

        assert result.definition is None
        assert {issue.code for issue in result.issues} >= {
            "external_skill_path",
            "resources_not_migrated",
        }

    def test_style_only_skill_is_not_silently_executable(self):
        skill = SkillConfig(
            id="friendly-tone",
            description="Use a concise and friendly writing style",
            instructions="Always use a concise, friendly tone and a warm style.",
        )

        result = convert_skill_to_play_draft(skill, target_name="agent")

        assert result.definition is None
        assert any(issue.code == "not_executable_skill" for issue in result.issues)
