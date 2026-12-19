"""Tests for the Play durable runtime contract and recovery metadata."""

import pytest

from fivcplayground.plays.durable import (
    PlayDurableCheckpoint,
    PlayDurableRunHandle,
    PlayPythonDurableRuntime,
    build_play_idempotency_key,
    play_unknown_side_effect_error,
)
from fivcplayground.plays.types import PlayDefinition, PlayError


class FakeHandle:
    def __init__(self, run_id):
        self.id = run_id
        self.run = None
        self.taken_over = False
        self.cancelled = False

    async def wait_async(self):
        return self.run

    async def get_async(self):
        return self.run

    async def cancel_async(self, reason=None):
        self.cancelled = True

    async def take_over_async(self):
        self.taken_over = True


class FakeEngine:
    def __init__(self):
        self.handles = {}

    async def start_async(self, definition, input, run_id=None):
        handle = FakeHandle(run_id or "run-1")
        self.handles[handle.id] = handle
        return handle

    async def attach_async(self, run_id):
        return self.handles[run_id]

    async def take_over_async(self, run_id):
        await self.handles[run_id].take_over_async()


class TestPlayPythonDurableRuntime:
    @pytest.mark.asyncio
    async def test_durable_runtime_can_attach_and_take_over_existing_run(self):
        engine = FakeEngine()
        runtime_a = PlayPythonDurableRuntime(engine)
        definition = PlayDefinition(
            format="play/v1",
            id="demo",
            scenes=[{"id": "a", "type": "builtin", "config": {"ref": "a"}}],
        )

        started = await runtime_a.start_async(definition, {}, run_id="run-1")
        attached = await PlayPythonDurableRuntime(engine).attach_async("run-1")
        await attached.take_over_async()

        assert isinstance(attached, PlayDurableRunHandle)
        assert attached.id == started.id == "run-1"
        assert engine.handles["run-1"].taken_over is True

    @pytest.mark.asyncio
    async def test_durable_handle_delegates_cancel_and_query(self):
        engine = FakeEngine()
        handle = await PlayPythonDurableRuntime(engine).start_async(
            {
                "format": "play/v1",
                "id": "demo",
                "scenes": [{"id": "a", "type": "builtin"}],
            },
            {},
            run_id="run-1",
        )

        await handle.cancel_async("stop")
        await handle.get_async()

        assert engine.handles["run-1"].cancelled is True


class TestPlayDurableCheckpoint:
    def test_checkpoint_and_idempotency_key_are_portable(self):
        checkpoint = PlayDurableCheckpoint(
            run_id="run-1",
            scene_id="fetch",
            attempt=2,
            idempotency_key=build_play_idempotency_key("run-1", "fetch", 2),
            status="unknown",
            result=None,
        )

        assert checkpoint.idempotency_key == "play:run-1:fetch:2"
        assert checkpoint.status == "unknown"


class TestPlaySideEffectError:
    def test_unknown_side_effect_is_explicit_and_retryable(self):
        error = play_unknown_side_effect_error("request may have reached the server")

        assert isinstance(error, PlayError)
        assert error.code == "side_effect_unknown"
        assert error.retryable is True
