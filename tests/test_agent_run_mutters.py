"""Tests for AgentRunMutter timeline collection and persistence."""

import tempfile
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from google.adk.models import BaseLlm as AdkModelUnderlying
from pydantic import ValidationError

from fivcplayground.agents import AgentConfig
from fivcplayground.agents.types.base import (
    AgentRun,
    AgentRunMutter,
    AgentRunMutterCollector,
    AgentRunSession,
)
from fivcplayground.agents.types.repositories.files import FileAgentRunRepository
from fivcplayground.agents.types.repositories.sqlite import SqliteAgentRunRepository
from fivcplayground.utils import OutputDir
from fivcplayground.backends.adk.agents import AdkAgentRunnable
from fivcplayground.backends.strands.agents import StrandsAgentRunnable
from google.adk.events import Event
from google.genai.types import Content, Part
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


def _create_adk_event(
    text: str | None = None,
    func_calls: list | None = None,
    func_responses: list | None = None,
    is_final: bool = False,
    partial: bool = False,
):
    mock_event = MagicMock(spec=Event)
    mock_event.is_final_response.return_value = is_final
    mock_event.partial = partial

    if text:
        part = MagicMock(spec=Part)
        part.text = text
        part.function_call = None
        part.function_response = None
        mock_event.content = MagicMock(spec=Content)
        mock_event.content.parts = [part]
    else:
        mock_event.content = MagicMock(spec=Content)
        mock_event.content.parts = []

    mock_event.get_function_calls.return_value = func_calls or []
    mock_event.get_function_responses.return_value = func_responses or []
    return mock_event


def _make_adk_agent() -> AdkAgentRunnable:
    return AdkAgentRunnable(
        AgentConfig(id="test_agent", model_id="test-model", system_prompt="t"),
        Mock(spec=AdkModelUnderlying),
    )


@pytest.mark.asyncio
async def test_adk_collects_intermediate_text_and_tool_call():
    agent = _make_adk_agent()
    runner = Mock()
    func_call = MagicMock()
    func_call.id = "call-123"
    func_call.name = "calculator"
    func_call.args = {"expression": "2+2"}
    func_response = MagicMock()
    func_response.id = "call-123"
    func_response.response = {"result": 4}

    text_event = _create_adk_event(text="我先算一下", is_final=False)
    tool_event = _create_adk_event(func_calls=[func_call], is_final=False)
    result_event = _create_adk_event(func_responses=[func_response], is_final=False)
    final_event = _create_adk_event(text="结果是 4", is_final=True)

    async def mock_run(*args, **kwargs):
        yield text_event
        yield tool_event
        yield result_event
        yield final_event

    runner.run_async = mock_run
    with patch("fivcplayground.backends.adk.agents.Runner", return_value=runner):
        events = [item async for item in agent.stream_async(query="2+2")]

    final = events[-1][1]
    assert final.reply.text == "结果是 4"
    assert final.mutters == [
        AgentRunMutter(text="我先算一下"),
        AgentRunMutter(tool_call="call-123"),
    ]


@pytest.mark.asyncio
async def test_adk_ignores_partial_chunks():
    agent = _make_adk_agent()
    runner = Mock()
    partial_event = _create_adk_event(text="Hel", is_final=False, partial=True)
    final_event = _create_adk_event(text="Hello", is_final=True)

    async def mock_run(*args, **kwargs):
        yield partial_event
        yield final_event

    runner.run_async = mock_run
    with patch("fivcplayground.backends.adk.agents.Runner", return_value=runner):
        events = [item async for item in agent.stream_async(query="hi")]

    assert events[-1][1].reply.text == "Hello"
    assert events[-1][1].mutters is None


async def _round_trip(repo, session_id: str, runtime: AgentRun) -> AgentRun:
    await repo.update_agent_run_session_async(
        AgentRunSession(id=session_id, agent_id="test-agent")
    )
    await repo.update_agent_run_async(session_id, runtime)
    retrieved = await repo.get_agent_run_async(session_id, runtime.id)
    assert retrieved is not None
    return retrieved


@pytest.mark.asyncio
async def test_file_repository_round_trips_mutters():
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = FileAgentRunRepository(output_dir=OutputDir(tmpdir))
        runtime = AgentRun(
            agent_id="test-agent",
            mutters=[
                AgentRunMutter(text="我先算一下"),
                AgentRunMutter(tool_call="call-123"),
            ],
        )
        retrieved = await _round_trip(repo, "session-file", runtime)
        assert retrieved.mutters == runtime.mutters


@pytest.mark.asyncio
async def test_sqlite_repository_round_trips_mutters():
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = SqliteAgentRunRepository(output_dir=OutputDir(tmpdir))
        runtime = AgentRun(
            agent_id="test-agent",
            mutters=[
                AgentRunMutter(text="我先算一下"),
                AgentRunMutter(tool_call="call-123"),
            ],
        )
        retrieved = await _round_trip(repo, "session-sqlite", runtime)
        assert retrieved.mutters == runtime.mutters
        listed = await repo.list_agent_runs_async("session-sqlite")
        assert listed[0].mutters == runtime.mutters
