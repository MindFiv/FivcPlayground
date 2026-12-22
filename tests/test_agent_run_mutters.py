"""Tests for AgentRunMutter timeline collection and persistence."""

import pytest
from pydantic import ValidationError

from fivcplayground.agents.types.base import (
    AgentRun,
    AgentRunMutter,
    AgentRunMutterCollector,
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
