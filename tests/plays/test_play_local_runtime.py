"""Tests for local Play execution and failure handling."""

import asyncio

import pytest

from fivcplayground.plays.local import PlayPythonLocalRuntime
from fivcplayground.plays.types import PlayResult


class TestPlayPythonLocalRuntime:
    @pytest.mark.asyncio
    async def test_local_runtime_runs_typed_two_scene_pipeline(self):
        seen = []

        async def execute(scene, inputs, attempt):
            seen.append((scene.id, inputs, attempt))
            if scene.id == "first":
                return PlayResult(value={"count": 3})
            return PlayResult(value={"answer": inputs["payload"]["count"] + 1})

        definition = {
            "format": "play/v1",
            "id": "pipeline",
            "inputs": {"name": {"required": True}},
            "scenes": [
                {"id": "first", "type": "builtin", "config": {"ref": "one"}},
                {
                    "id": "second",
                    "type": "builtin",
                    "inputs": {"payload": "results.first.value"},
                    "config": {"ref": "two"},
                },
            ],
            "cues": [{"from_scene": "first", "to_scene": "second"}],
            "outputs": {"answer": "results.second.value.answer"},
        }
        runtime = PlayPythonLocalRuntime(execute_scene=execute)

        handle = await runtime.start_async(definition, {"name": "Ada"})
        run = await handle.wait_async()

        assert run.status == "succeeded"
        assert run.results["first"].value == {"count": 3}
        assert run.results["second"].value == {"answer": 4}
        assert seen[1][1] == {"payload": {"count": 3}}

    @pytest.mark.asyncio
    async def test_local_runtime_cannot_attach_across_processes(self):
        runtime = PlayPythonLocalRuntime(
            execute_scene=lambda *_: PlayResult(value=True)
        )

        with pytest.raises(NotImplementedError):
            await runtime.attach_async("missing")

    @pytest.mark.asyncio
    async def test_local_runtime_rejects_invalid_definition_before_creating_run(self):
        called = False

        async def execute(*_):
            nonlocal called
            called = True

        runtime = PlayPythonLocalRuntime(execute_scene=execute)
        definition = {
            "format": "play/v1",
            "id": "invalid",
            "scenes": [{"id": "a", "type": "builtin"}, {"id": "b", "type": "builtin"}],
            "cues": [
                {"from_scene": "a", "to_scene": "b"},
                {"from_scene": "b", "to_scene": "a"},
            ],
        }

        with pytest.raises(ValueError, match="cycle"):
            await runtime.start_async(definition, {})

        assert called is False
        assert await runtime.run_repository.get_async("invalid-run") is None

    @pytest.mark.asyncio
    async def test_local_runtime_cancels_active_siblings_and_blocks_pending_scenes(
        self,
    ):
        started = asyncio.Event()
        never_finish = asyncio.Event()

        async def execute(scene, inputs, attempt):
            if scene.id == "a":
                return PlayResult(value="ok")
            if scene.id == "bad":
                await started.wait()
                raise RuntimeError("boom")
            if scene.id == "slow":
                started.set()
                await never_finish.wait()
                return PlayResult(value="late")
            return PlayResult(value="should not run")

        runtime = PlayPythonLocalRuntime(execute_scene=execute)
        definition = {
            "format": "play/v1",
            "id": "fail-fast",
            "scenes": [
                {"id": "a", "type": "builtin", "config": {"ref": "a"}},
                {"id": "bad", "type": "builtin", "config": {"ref": "bad"}},
                {"id": "slow", "type": "builtin", "config": {"ref": "slow"}},
                {"id": "later", "type": "builtin", "config": {"ref": "later"}},
            ],
            "cues": [
                {"from_scene": "a", "to_scene": "bad"},
                {"from_scene": "a", "to_scene": "slow"},
                {"from_scene": "bad", "to_scene": "later"},
            ],
            "limits": {"max_parallel": 3},
        }

        run = await (await runtime.start_async(definition, {})).wait_async()

        assert run.status == "failed"
        assert run.scenes["bad"].status == "failed"
        assert run.scenes["slow"].status == "cancelled"
        assert run.scenes["later"].status == "blocked"
        assert run.results["a"].value == "ok"
        assert "slow" not in run.results
