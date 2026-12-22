# AgentRun Mutters Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep `reply.text` as the last-round final reply, and record earlier assistant visible text plus tool-call ids on `AgentRun.mutters`.

**Architecture:** Add `AgentRunMutter` and `AgentRun.mutters`. Collect a timeline from complete Strands/ADK round events with a pending last-round text buffer. Persist `mutters` through File dump and a new SQLite column. Session replay, structured output, and `run_async()` stay unchanged.

**Tech Stack:** Python 3.11+, Pydantic v2, pytest, existing Strands/ADK backends, File and SQLite repositories.

**Spec:** `docs/superpowers/specs/2026-12-22-agent-run-mutters-design.md`

## Global Constraints

- `reply.text` remains the last-round assistant text
- `AgentRunMutter.tool_call` stores a tool call id string only
- Each mutter sets exactly one of `text` or `tool_call`
- Session replay rebuilds history from `query` + `reply.text` only
- Collect in Strands and ADK; Pipecat leaves `mutters` empty
- Empty timelines persist as `None`
- Do not build `mutters` from token-level `STREAM` deltas

## File Map

| File | Responsibility |
|------|----------------|
| `src/fivcplayground/agents/types/base.py` | `AgentRunMutter`, `AgentRun.mutters`, collector helper |
| `src/fivcplayground/agents/types/__init__.py` | Export `AgentRunMutter` |
| `src/fivcplayground/agents/__init__.py` | Export `AgentRunMutter` |
| `src/fivcplayground/backends/strands/agents.py` | Collect mutters from complete `"message"` events |
| `src/fivcplayground/backends/adk/agents.py` | Collect mutters from non-partial complete events |
| `src/fivcplayground/agents/types/repositories/sqlite.py` | Persist and load `mutters` |
| `docs/DESIGN.md` | Document the new model fields |
| `tests/test_agent_run_mutters.py` | Model, backend, and repository tests |

---

### Task 1: AgentRunMutter model

**Files:**
- Modify: `src/fivcplayground/agents/types/base.py`
- Modify: `src/fivcplayground/agents/types/__init__.py`
- Modify: `src/fivcplayground/agents/__init__.py`
- Test: `tests/test_agent_run_mutters.py`

**Interfaces:**
- Produces: `AgentRunMutter(text: str | None = None, tool_call: str | None = None)`, `AgentRun.mutters: list[AgentRunMutter] | None = None`

- [ ] **Step 1: Write the failing tests**

```python
import pytest
from pydantic import ValidationError

from fivcplayground.agents.types.base import AgentRun, AgentRunMutter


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_agent_run_mutters.py -v`
Expected: FAIL with import error for `AgentRunMutter`

- [ ] **Step 3: Implement the model**

In `base.py`, import `model_validator` and add:

```python
class AgentRunMutter(BaseModel):
    """One timeline step from an agent run, excluding the last-round reply."""

    text: str | None = Field(default=None, description="Assistant visible text")
    tool_call: str | None = Field(
        default=None, description="Tool call id referencing AgentRun.tool_calls"
    )

    @model_validator(mode="after")
    def _exactly_one_field(self) -> "AgentRunMutter":
        has_text = self.text is not None
        has_tool = self.tool_call is not None
        if has_text == has_tool:
            raise ValueError(
                "AgentRunMutter requires exactly one of text or tool_call"
            )
        return self
```

Add to `AgentRun`:

```python
mutters: list[AgentRunMutter] | None = Field(
    default=None,
    description="Intermediate assistant texts and tool call ids before the last-round reply",
)
```

Export `AgentRunMutter` from both package `__init__.py` files.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_agent_run_mutters.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/agents/types/base.py src/fivcplayground/agents/types/__init__.py src/fivcplayground/agents/__init__.py tests/test_agent_run_mutters.py
git commit -m "feat: add AgentRunMutter timeline model"
```

---

### Task 2: Shared mutter collector

**Files:**
- Modify: `src/fivcplayground/agents/types/base.py`
- Test: `tests/test_agent_run_mutters.py`

**Interfaces:**
- Consumes: `AgentRunMutter`
- Produces: `AgentRunMutterCollector.observe_text(text: str) -> None`, `observe_tool_call(tool_call_id: str) -> None`, `snapshot() -> list[AgentRunMutter] | None`, `finish() -> list[AgentRunMutter] | None`

- [ ] **Step 1: Write the failing tests**

```python
from fivcplayground.agents.types.base import AgentRunMutter, AgentRunMutterCollector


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_agent_run_mutters.py::test_collector_keeps_last_round_text_out_of_mutters -v`
Expected: FAIL with import error for `AgentRunMutterCollector`

- [ ] **Step 3: Implement the collector**

```python
class AgentRunMutterCollector:
    """Collect intermediate texts and tool call ids, excluding last-round text."""

    def __init__(self) -> None:
        self._mutters: list[AgentRunMutter] = []
        self._pending_text: str | None = None

    def observe_text(self, text: str) -> None:
        if not text:
            return
        if self._pending_text is not None:
            self._mutters.append(AgentRunMutter(text=self._pending_text))
        self._pending_text = text

    def observe_tool_call(self, tool_call_id: str) -> None:
        if not tool_call_id:
            return
        if self._pending_text is not None:
            self._mutters.append(AgentRunMutter(text=self._pending_text))
            self._pending_text = None
        self._mutters.append(AgentRunMutter(tool_call=tool_call_id))

    def snapshot(self) -> list[AgentRunMutter] | None:
        return list(self._mutters) or None

    def finish(self) -> list[AgentRunMutter] | None:
        self._pending_text = None
        return self.snapshot()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_agent_run_mutters.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/agents/types/base.py tests/test_agent_run_mutters.py
git commit -m "feat: add AgentRun mutter collector"
```

---

### Task 3: Strands collection

**Files:**
- Modify: `src/fivcplayground/backends/strands/agents.py`
- Test: `tests/test_agent_run_mutters.py`

**Interfaces:**
- Consumes: `AgentRunMutterCollector`
- Produces: Strands `AgentRun.mutters` populated on FINISH

- [ ] **Step 1: Write the failing tests**

```python
from unittest.mock import AsyncMock, Mock, patch
import pytest
from fivcplayground.agents import AgentConfig
from fivcplayground.agents.types.base import AgentRunMutter
from fivcplayground.backends.strands.agents import StrandsAgentRunnable
from tests.test_agent_stream import _make_strands_result


@pytest.mark.asyncio
async def test_strands_collects_intermediate_text_and_tool_call():
    agent = StrandsAgentRunnable(
        AgentConfig(id="test-agent", description="t", system_prompt="t"),
        Mock(),
    )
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
    agent = StrandsAgentRunnable(
        AgentConfig(id="test-agent", description="t", system_prompt="t"),
        Mock(),
    )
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_agent_run_mutters.py::test_strands_collects_intermediate_text_and_tool_call -v`
Expected: FAIL because `mutters` is `None`

- [ ] **Step 3: Implement Strands collection**

Add helpers in `strands/agents.py`:

```python
def _assistant_message_text(message: dict) -> str:
    parts = []
    for block in message.get("content", []):
        text = block.get("text")
        if text:
            parts.append(text)
    return "".join(parts)
```

In `stream_async`, create `mutter_collector = AgentRunMutterCollector()` after `agent_run` is created. Inside the `"message"` branch, after existing tool handling:

```python
if message.get("role") != "user":
    text = _assistant_message_text(message)
    if text:
        mutter_collector.observe_text(text)
    for block in message.get("content", []):
        tool_use = block.get("toolUse")
        if tool_use and tool_use.get("toolUseId"):
            mutter_collector.observe_tool_call(tool_use.get("toolUseId"))
agent_run.mutters = mutter_collector.snapshot()
```

Before yielding FINISH:

```python
agent_run.mutters = mutter_collector.finish()
```

Record every `toolUseId`, including `generate_structured_output` when that tool appears. Do not change `reply.text = str(agent_output)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_agent_run_mutters.py tests/test_agent_stream.py tests/test_agents_runtime.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/backends/strands/agents.py tests/test_agent_run_mutters.py
git commit -m "feat: collect Strands mutters from complete messages"
```

---

### Task 4: ADK collection

**Files:**
- Modify: `src/fivcplayground/backends/adk/agents.py`
- Test: `tests/test_agent_run_mutters.py`

**Interfaces:**
- Consumes: `AgentRunMutterCollector`
- Produces: ADK `AgentRun.mutters` populated on FINISH

- [ ] **Step 1: Write the failing tests**

```python
from unittest.mock import MagicMock, Mock, patch
from google.adk.models import BaseLlm as AdkModelUnderlying
from fivcplayground.backends.adk.agents import AdkAgentRunnable
from tests.test_adk_agent_runtime import _create_mock_event


def _make_adk_agent():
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

    text_event = _create_mock_event(text="我先算一下", is_final=False)
    text_event.partial = False
    tool_event = _create_mock_event(func_calls=[func_call], is_final=False)
    tool_event.partial = False
    result_event = _create_mock_event(func_responses=[func_response], is_final=False)
    result_event.partial = False
    final_event = _create_mock_event(text="结果是 4", is_final=True)
    final_event.partial = False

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
    partial_event = _create_mock_event(text="Hel", is_final=False)
    partial_event.partial = True
    final_event = _create_mock_event(text="Hello", is_final=True)
    final_event.partial = False

    async def mock_run(*args, **kwargs):
        yield partial_event
        yield final_event

    runner.run_async = mock_run
    with patch("fivcplayground.backends.adk.agents.Runner", return_value=runner):
        events = [item async for item in agent.stream_async(query="hi")]

    assert events[-1][1].reply.text == "Hello"
    assert events[-1][1].mutters is None
```

Treat only `partial is True` as a partial event so MagicMock defaults do not look partial.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_agent_run_mutters.py::test_adk_collects_intermediate_text_and_tool_call tests/test_agent_run_mutters.py::test_adk_ignores_partial_chunks -v`
Expected: FAIL because `mutters` is `None`

- [ ] **Step 3: Implement ADK collection**

Create `mutter_collector = AgentRunMutterCollector()` with `agent_run`. In the event loop, after tool handling:

```python
if getattr(event_data, "partial", None) is not True:
    if agent_delta:
        mutter_collector.observe_text(agent_delta)
    for event_call in event_data.get_function_calls():
        if event_call.id:
            mutter_collector.observe_tool_call(event_call.id)
    agent_run.mutters = mutter_collector.snapshot()
```

Call `observe_tool_call` only for newly recorded calls, in the same place the backend already skips duplicates. Before FINISH:

```python
agent_run.mutters = mutter_collector.finish()
```

Keep `reply.text` sourced from the final response.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_agent_run_mutters.py tests/test_agent_stream.py tests/test_adk_agent_runtime.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/backends/adk/agents.py tests/test_agent_run_mutters.py
git commit -m "feat: collect ADK mutters from complete events"
```

---

### Task 5: Persistence

**Files:**
- Modify: `src/fivcplayground/agents/types/repositories/sqlite.py`
- Test: `tests/test_agent_run_mutters.py`

**Interfaces:**
- Consumes: `AgentRun.mutters`
- Produces: File and SQLite round-trip of `mutters`

- [ ] **Step 1: Write the failing tests**

```python
import tempfile
from fivcplayground.agents.types.base import AgentRunSession
from fivcplayground.agents.types.repositories.files import FileAgentRunRepository
from fivcplayground.agents.types.repositories.sqlite import SqliteAgentRunRepository
from fivcplayground.utils import OutputDir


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_agent_run_mutters.py::test_sqlite_repository_round_trips_mutters -v`
Expected: FAIL because SQLite drops `mutters`. File repository may already pass.

- [ ] **Step 3: Implement SQLite persistence**

Add `mutters TEXT` to `CREATE TABLE agent_runtimes`.
Add migration:

```python
if "mutters" not in column_names:
    cursor.execute("ALTER TABLE agent_runtimes ADD COLUMN mutters TEXT")
```

Update INSERT to include `mutters`.
On read, `json.loads(row["mutters"])` when the column exists and is not null; otherwise `None`.
Pass `mutters` into both `get_agent_run_async` and `list_agent_runs_async`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_agent_run_mutters.py tests/test_sqlite_repository.py tests/test_agent_run_persistence_regression.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/agents/types/repositories/sqlite.py tests/test_agent_run_mutters.py
git commit -m "feat: persist AgentRun mutters in SQLite"
```

---

### Task 6: Docs and full verification

**Files:**
- Modify: `docs/DESIGN.md`

- [ ] **Step 1: Update DESIGN.md**

Add `AgentRunMutter` next to `AgentRunToolCall`, and state that `AgentRun.mutters` stores intermediate assistant text and tool call ids while `reply` remains the last-round reply.

- [ ] **Step 2: Run lint and tests**

Run: `uv run ruff check src tests`
Expected: no errors

Run: `uv run pytest -q`
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add docs/DESIGN.md docs/superpowers/plans/2026-12-23-agent-run-mutters.md
git commit -m "docs: describe AgentRun mutters timeline"
```
