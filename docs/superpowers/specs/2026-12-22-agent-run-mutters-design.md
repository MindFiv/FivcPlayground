# AgentRun Mutters Timeline

**Date:** 2026-12-22  
**Status:** Approved for planning  
**Scope:** `AgentRun` public model, Strands and ADK backends, File and SQLite run repositories

## Goal

Keep `reply.text` as the last-round final assistant reply. Record earlier assistant visible text and tool-call positions on the same `AgentRun`, so callers can see which stage each tool invocation belonged to.

## Decisions

| Topic | Choice |
|-------|--------|
| Final reply | Unchanged: `reply.text` is the last-round assistant text |
| Extra timeline | New `AgentRun.mutters` field |
| Item type | `AgentRunMutter` with nullable `text` and `tool_call` |
| `tool_call` value | Tool call id string only; details stay in `run.tool_calls` |
| Item shape | One step per item: exactly one of `text` or `tool_call` |
| Session replay | Unchanged: rebuild history from `query` + `reply.text` only |
| Backends | Collect in Strands and ADK; Pipecat leaves `mutters` empty |
| Tool results | Stay in `tool_calls`; they are not copied into `mutters` |

## Data Model

Add to `src/fivcplayground/agents/types/base.py`:

```python
class AgentRunMutter(BaseModel):
    text: str | None = None
    tool_call: str | None = None  # tool call id
```

Add to `AgentRun`:

```python
mutters: list[AgentRunMutter] | None = None
```

Export `AgentRunMutter` from `fivcplayground.agents.types` and `fivcplayground.agents`.

### Invariants

1. Each mutter sets exactly one of `text` or `tool_call`. The other field stays `None`.
2. If one model round has both visible text and tool calls, emit the text item first, then one `tool_call` item per tool, in event order.
3. `tool_call` stores the same id used as the key in `AgentRun.tool_calls`.
4. `reply.text` remains the last-round final assistant text. That final text is not duplicated in `mutters`.
5. Empty timelines persist as `None`.
6. Missing `mutters` on old persisted runs loads as `None`.

Example:

```python
run.mutters = [
    AgentRunMutter(text="我先算一下"),
    AgentRunMutter(tool_call="call-123"),
]
run.tool_calls["call-123"]  # full AgentRunToolCall
run.reply.text = "结果是 4"
```

## Collection

Collect from complete round events already seen by each backend. Do not build `mutters` from token-level `STREAM` deltas.

Keep a pending assistant text buffer:

1. When a complete assistant visible text arrives, replace the pending buffer with that text.
2. When a tool call arrives, flush any pending text into `mutters`, then append `AgentRunMutter(tool_call=<id>)`.
3. When a later complete assistant text arrives, flush the previous pending text into `mutters`, then buffer the new text.
4. At finish, do not append the pending last-round text to `mutters`. Write `reply.text` with the backend's existing last-round extraction: Strands `str(AgentResult)`, ADK final-response text. The pending buffer is only used to decide which earlier texts belong in `mutters`.
5. If the run ends with tool calls and no later assistant text, `mutters` still contains those tool call ids. `reply.text` keeps the current backend behavior.

`generate_structured_output` is recorded in `mutters` when it is recorded in `tool_calls`.

### Strands

- Use complete `"message"` events.
- Read assistant `text` blocks from message content.
- Read `toolUse.toolUseId` for tool items.
- Ignore `toolResult` messages for `mutters`.
- Ignore `"data"` stream chunks for `mutters`.
- Keep `reply.text = str(AgentResult)` as today, including the current last-message stringification.
- Store mutter `text` as the complete assistant message text, without adding `AgentResult`'s extra trailing newline.

### ADK

- Ignore events with `partial=True`.
- Non-final complete visible text updates the pending text buffer.
- `get_function_calls()` appends tool items after flushing pending text.
- `is_final_response()` text remains the source of `reply.text`.
- Function responses update `tool_calls` only.

### Pipecat

No collection in this change. `mutters` stays `None`.

## Unchanged Behavior

- `run_async()` return value
- CLI printing of the run result
- Structured-output parsing from the structured tool payload or last-round reply text
- Session history reconstruction from `query` and `reply.text`
- Live `STREAM` / `delta` events
- `AgentRunContent` fields

## Persistence

### File repository

`FileAgentRunRepository` already stores `agent_run.model_dump(mode="json")`. `mutters` is included automatically. Loading old JSON without `mutters` yields `None`.

### SQLite repository

`SqliteAgentRunRepository` currently persists a fixed column set and reconstructs `AgentRun` from those columns. This change must:

1. Add `mutters TEXT` to `agent_runtimes` for new databases.
2. Migrate existing databases with `ALTER TABLE agent_runtimes ADD COLUMN mutters TEXT`, following the existing `session_id` / `context` migration pattern.
3. Write `json.dumps(mutters)` on update.
4. Read and validate `mutters` in both `get_agent_run_async` and `list_agent_runs_async`.
5. Treat a missing or null column as `None`.

## Files to Update

- `src/fivcplayground/agents/types/base.py`
- `src/fivcplayground/agents/types/__init__.py`
- `src/fivcplayground/agents/__init__.py`
- `src/fivcplayground/backends/strands/agents.py`
- `src/fivcplayground/backends/adk/agents.py`
- `src/fivcplayground/agents/types/repositories/sqlite.py`
- `docs/DESIGN.md` — mention `AgentRunMutter` and `AgentRun.mutters`
- Tests covering model validation, Strands/ADK collection, and File/SQLite round-trip

## Tests

1. `AgentRunMutter` rejects an item unless exactly one of `text` or `tool_call` is set.
2. Strands multi-round tool run: `mutters` is intermediate text then tool call id; `reply.text` is the last-round text.
3. ADK multi-round tool run: same timeline contract.
4. ADK `partial=True` chunks do not appear in `mutters`.
5. Single-round run with no tools: `reply.text` matches current behavior; `mutters` is `None`.
6. File and SQLite repositories round-trip `mutters`.
7. Existing structured-output and session-replay tests still pass.

## Out of Scope

- Concatenating all rounds into `reply.text`
- Putting timeline data on `AgentRunContent`
- Replaying `mutters` into the next session turn
- Changing Pipecat turn persistence
- Embedding full `AgentRunToolCall` objects inside `mutters`
- Recording tool results inside `mutters`

## Success Criteria

- Callers can read `run.mutters` to see intermediate assistant text and the tool-call ids that followed it
- `reply.text` remains the last-round final reply
- Session replay, structured output, and `run_async()` stay compatible
- File and SQLite storage preserve `mutters`
