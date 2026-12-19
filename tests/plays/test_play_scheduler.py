"""Tests for Play scene scheduling and state transitions."""

from datetime import datetime

from fivcplayground.plays.scheduler import PlayScheduler
from fivcplayground.plays.types import PlayDefinition, PlayResult, PlayRun, PlaySceneRun


def make_run(definition):
    return PlayRun(
        id="run-1",
        definition_id=definition.id,
        definition_version=definition.version,
        input={"flag": "yes"},
        input_digest="digest",
        status="running",
        scenes={
            scene.id: PlaySceneRun(status="pending") for scene in definition.scenes
        },
        started_at=datetime.now(),
    )


class TestPlayScheduler:
    def test_entry_and_dependency_scenes_become_ready_in_definition_order(self):
        definition = PlayDefinition(
            format="play/v1",
            id="demo",
            scenes=[
                {"id": "a", "type": "builtin", "config": {"ref": "a"}},
                {"id": "b", "type": "builtin", "config": {"ref": "b"}},
                {"id": "c", "type": "builtin", "config": {"ref": "c"}},
            ],
            cues=[
                {"from_scene": "a", "to_scene": "b"},
                {"from_scene": "a", "to_scene": "c"},
            ],
            limits={"max_parallel": 2},
        )
        run = make_run(definition)
        scheduler = PlayScheduler(definition, run)

        assert scheduler.ready_scenes() == ["a"]
        scheduler.start_scene("a", {})
        scheduler.finish_scene("a", PlayResult(value={"ok": True}), None)

        assert scheduler.ready_scenes() == ["b", "c"]

    def test_false_condition_skips_target_scene(self):
        definition = PlayDefinition(
            format="play/v1",
            id="demo",
            scenes=[
                {"id": "a", "type": "builtin", "config": {"ref": "a"}},
                {"id": "b", "type": "builtin", "config": {"ref": "b"}},
            ],
            cues=[
                {
                    "from_scene": "a",
                    "to_scene": "b",
                    "when": {"path": "input.flag", "op": "eq", "value": "no"},
                }
            ],
        )
        run = make_run(definition)
        scheduler = PlayScheduler(definition, run)

        scheduler.start_scene("a", {})
        scheduler.finish_scene("a", PlayResult(value={"ok": True}), None)

        assert run.scenes["b"].status == "skipped"
        assert scheduler.ready_scenes() == []

    def test_success_publishes_result_and_failure_fail_fast_cancels_running_scenes(
        self,
    ):
        definition = PlayDefinition(
            format="play/v1",
            id="demo",
            scenes=[
                {"id": "a", "type": "builtin", "config": {"ref": "a"}},
                {"id": "b", "type": "builtin", "config": {"ref": "b"}},
                {"id": "c", "type": "builtin", "config": {"ref": "c"}},
            ],
            cues=[
                {"from_scene": "a", "to_scene": "b"},
                {"from_scene": "a", "to_scene": "c"},
            ],
        )
        run = make_run(definition)
        scheduler = PlayScheduler(definition, run)

        scheduler.start_scene("a", {})
        scheduler.finish_scene("a", PlayResult(value="done"), None)
        scheduler.start_scene("b", {})
        scheduler.start_scene("c", {})
        scheduler.finish_scene("b", None, {"code": "boom", "message": "failed"})

        assert run.results["a"].value == "done"
        assert run.scenes["b"].status == "failed"
        assert run.scenes["c"].status == "cancelled"
        assert run.status == "failed"

    def test_retry_returns_scene_to_ready_before_fail_fast(self):
        definition = PlayDefinition(
            format="play/v1",
            id="demo",
            scenes=[
                {
                    "id": "a",
                    "type": "builtin",
                    "config": {"ref": "a"},
                    "retry": {"max_attempts": 2, "idempotent": True},
                }
            ],
        )
        run = make_run(definition)
        scheduler = PlayScheduler(definition, run)

        scheduler.start_scene("a", {})
        scheduler.finish_scene("a", None, {"code": "temporary", "message": "retry"})

        assert run.scenes["a"].status == "ready"
        assert run.status == "running"
        assert scheduler.ready_scenes() == ["a"]
