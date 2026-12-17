import asyncio

import pytest

from fivcplayground.plays.local import PlayPythonLocalRuntime
from fivcplayground.plays.types import PlayResult


@pytest.mark.asyncio
async def test_local_runtime_runs_typed_two_scene_pipeline():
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
async def test_local_runtime_cannot_attach_across_processes():
    runtime = PlayPythonLocalRuntime(execute_scene=lambda *_: PlayResult(value=True))

    with pytest.raises(NotImplementedError):
        await runtime.attach_async("missing")
