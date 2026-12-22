"""Tests for AgentRunMutter timeline collection and persistence."""

from unittest.mock import AsyncMock, Mock, patch

import pytest
from pydantic import ValidationError

from fivcplayground.agents import AgentConfig
from fivcplayground.agents.types.base import (
    AgentRun,
    AgentRunMutter,
    AgentRunMutterCollector,
)
from fivcplayground.backends.strands.agents import StrandsAgentRunnable
from strands.agent import AgentResult as StrandsAgentResult
from strands.telemetry.metrics import EventLoopMetrics


def _make_strands_result(text: str) -> StrandsAgentResult:
    return StrandsAgentResult(
        stop_reason="end_turn",
        message={"role": "assistant", "content": [{"text": text}]},
        metrics=EventLoopMetrics(),
        state={},
    )


def test_mutter_accepts_text_only():
    mutter = AgentRunMutter(text="我先算一下")
    assert mutter.text == "我先算一下"
    assert mutter.tool_call is None


def test_mutter_accepts_tool_call_only():
    mutter = AgentRunMutter(tool_call="call-123")
    assert mutter.tool_call == "call-123"
    assert mutter.text is None


def test_mutter_rejects_empty_item():
    with pytest.raises(ValidationError):
        AgentRunMutter()


def test_mutter_rejects_both_fields():
    with pytest.raises(ValidationError):
        AgentRunMutter(text="我先算一下", tool_call="call-123")


def test_agent_run_mutters_default_none():
    run = AgentRun(agent_id="agent-1")
    assert run.mutters is None


def test_collector_keeps_last_round_text_out_of_mutters():
    collector = AgentRunMutterCollector()
    collector.observe_text("我先算一下")
    collector.observe_tool_call("call-123")
    collector.observe_text("结果是 4")
    assert collector.finish() == [
        AgentRunMutter(text="我先算一下"),
        AgentRunMutter(tool_call="call-123"),
    ]


def test_collector_returns_none_for_single_round_text():
    collector = AgentRunMutterCollector()
    collector.observe_text("Hello")
    assert collector.finish() is None


def _make_strands_agent() -> StrandsAgentRunnable:
    return StrandsAgentRunnable(
        AgentConfig(id="test-agent", description="t", system_prompt="t"),
        Mock(),
    )


@pytest.mark.asyncio
async def test_strands_collects_intermediate_text_and_tool_call():
    agent = _make_strands_agent()
    underlying = AsyncMock()

    async def mock_stream(*args, **kwargs):
        yield {"data": "我先"}
        yield {
            "message": {
                "role": "assistant",
                "content": [
                    {"text": "我先算一下"},
                    {
                        "toolUse": {
                            "toolUseId": "call-123",
                            "name": "calculator",
                            "input": {"expression": "2+2"},
                        }
                    },
                ],
            }
        }
        yield {
            "message": {
                "role": "user",
                "content": [
                    {
                        "toolResult": {
                            "toolUseId": "call-123",
                            "status": "success",
                            "content": [{"text": "4"}],
                        }
                    }
                ],
            }
        }
        yield {"message": {"role": "assistant", "content": [{"text": "结果是 4"}]}}
        yield {"result": _make_strands_result("结果是 4")}

    underlying.stream_async = mock_stream
    with patch(
        "fivcplayground.backends.strands.agents.StrandsAgentUnderlying",
        return_value=underlying,
    ):
        events = [item async for item in agent.stream_async(query="2+2")]

    final = events[-1][1]
    assert final.reply.text == "结果是 4\n"
    assert final.mutters == [
        AgentRunMutter(text="我先算一下"),
        AgentRunMutter(tool_call="call-123"),
    ]


@pytest.mark.asyncio
async def test_strands_single_round_leaves_mutters_empty():
    agent = _make_strands_agent()
    underlying = AsyncMock()

    async def mock_stream(*args, **kwargs):
        yield {"data": "Hello"}
        yield {"message": {"role": "assistant", "content": [{"text": "Hello"}]}}
        yield {"result": _make_strands_result("Hello")}

    underlying.stream_async = mock_stream
    with patch(
        "fivcplayground.backends.strands.agents.StrandsAgentUnderlying",
        return_value=underlying,
    ):
        events = [item async for item in agent.stream_async(query="hi")]

    assert events[-1][1].reply.text == "Hello\n"
    assert events[-1][1].mutters is None
