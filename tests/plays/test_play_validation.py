"""Tests for Play graph, data reference, and capability validation."""

from fivcplayground.plays.bindings import PlayBindingSet
from fivcplayground.plays.types import PlayDefinition, PlayScene
from fivcplayground.plays.validation import validate_play_definition


def definition(*, scenes, cues=None, outputs=None):
    return PlayDefinition(
        format="play/v1",
        id="demo",
        scenes=scenes,
        cues=cues or [],
        outputs=outputs,
    )


def scene(scene_id, scene_type="builtin", *, inputs=None, config=None, retry=None):
    data = {
        "id": scene_id,
        "type": scene_type,
        "inputs": inputs or {},
        "config": config or {"ref": "noop"},
    }
    if retry is not None:
        data["retry"] = retry
    return PlayScene(**data)


class TestPlayDefinitionValidation:
    def test_validation_reports_duplicate_scene_and_self_edge(self):
        play = definition(
            scenes=[scene("a"), scene("a")],
            cues=[{"from_scene": "a", "to_scene": "a"}],
        )

        issues = validate_play_definition(play)

        assert {issue.code for issue in issues} >= {"duplicate_scene_id", "self_edge"}

    def test_validation_reports_cycle_and_unknown_scene_reference(self):
        play = definition(
            scenes=[scene("a"), scene("b")],
            cues=[
                {"from_scene": "a", "to_scene": "b"},
                {"from_scene": "b", "to_scene": "a"},
                {"from_scene": "missing", "to_scene": "b"},
            ],
        )

        issues = validate_play_definition(play)

        assert any(issue.code == "cycle" for issue in issues)
        assert any(issue.code == "unknown_scene" for issue in issues)

    def test_validation_rejects_non_idempotent_retry(self):
        play = definition(
            scenes=[
                scene(
                    "a",
                    retry={"max_attempts": 2, "idempotent": False},
                )
            ]
        )

        issues = validate_play_definition(play)

        assert any(issue.code == "retry_requires_idempotent" for issue in issues)

    def test_validation_rejects_data_reference_to_non_predecessor(self):
        play = definition(
            scenes=[
                scene("a"),
                scene("b", inputs={"value": "results.a.value"}),
            ],
            outputs={"answer": "results.b.value"},
        )

        issues = validate_play_definition(play)

        assert any(issue.code == "missing_data_edge" for issue in issues)

    def test_validation_reports_missing_host_capability(self):
        play = definition(
            scenes=[
                scene("agent", "agent", config={"ref": "researcher"}),
                scene("builtin", config={"ref": "normalize"}),
            ]
        )
        bindings = PlayBindingSet(agents={}, builtins={"normalize": object()})

        issues = validate_play_definition(play, bindings=bindings)

        assert [(issue.code, issue.path) for issue in issues] == [
            ("missing_capability", "scenes.agent.config.ref")
        ]
