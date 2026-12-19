"""Tests for Play host capability bindings."""

from fivcplayground.plays.bindings import PlayBindingSet
from fivcplayground.plays.types import PlayDefinition, PlayScene


class TestPlayBindingSet:
    def test_binding_set_resolves_registered_capabilities(self):
        agent = object()
        builtin = object()
        bindings = PlayBindingSet(
            agents={"researcher": agent}, builtins={"normalize": builtin}
        )

        assert bindings.resolve_agent("researcher") is agent
        assert bindings.resolve_builtin("normalize") is builtin

    def test_binding_set_reports_all_missing_capabilities(self):
        definition = PlayDefinition(
            format="play/v1",
            id="demo",
            scenes=[
                PlayScene(id="agent", type="agent", config={"ref": "missing-agent"}),
                PlayScene(
                    id="builtin", type="builtin", config={"ref": "missing-builtin"}
                ),
            ],
        )
        bindings = PlayBindingSet(agents={}, builtins={})

        issues = bindings.check(definition)

        assert [
            (issue.code, issue.path, issue.details["required"]) for issue in issues
        ] == [
            ("missing_capability", "scenes.agent.config.ref", "missing-agent"),
            ("missing_capability", "scenes.builtin.config.ref", "missing-builtin"),
        ]
