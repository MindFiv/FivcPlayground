# Play Portable Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a versioned, cross-runtime `play/v1` workflow contract with a Python implementation that supports local execution and durable cross-process takeover, while leaving DSH and Go as future adapters behind the same contract.

**Architecture:** Keep `PlayDefinition` as the portable source of truth and keep all host-specific Agent, model, tool, credential, storage, and execution details behind bindings and adapters. Implement pure validation, path/template resolution, and state-transition logic inside `plays/`; implement a local asyncio adapter for development and a Temporal-backed durable adapter for production. Store scene results once in `PlayRun.results` and expose DSH/Go compatibility fixtures without importing their SDKs into the Python contract.

**Tech Stack:** Python 3, Pydantic, JSON Schema, existing FivcPlayground Agent factories/repositories, `httpx`, Temporal Python SDK as an optional durable-runtime extra, pytest, pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-12-17-play-portable-workflow-design.md`

## Global Constraints

- All public Play classes use the `Play` prefix.
- The portable wire format is exactly `format: play/v1`.
- Public values use JSON types only; host SDK objects and exceptions never cross the contract.
- `PlayRun.results` is the only scene-result data plane; do not duplicate results in `PlaySceneRun`.
- Exact placeholders preserve JSON types; embedded string placeholders accept scalars only.
- URL fields use URL encoding; HTTP body fields preserve JSON structure.
- Fail-fast cancels running scenes, marks not-started scenes `blocked`, preserves completed results, then settles the run as failed.
- Production execution must support `attach_async(run_id)`, query, cancellation, and takeover after a process dies.
- The local asyncio adapter must be explicitly documented as non-durable.
- No changes to `agents/`, `tools/`, `models/`, or backend implementations are required; integration uses existing public factories and repositories.
- Do not install Temporal as a mandatory base dependency; expose it through an optional package extra.
- Do not implement Go or DSH adapters in this plan; publish the contract and adapter seams they must implement.

## Review Focus

- **Cross-process takeover after a worker dies:** a new process must attach by `run_id`, claim ownership, and avoid re-running completed scenes; test in the durable-runtime task with a fake durable engine before exercising Temporal.
- **Ambiguous side effects during takeover:** an Activity that completed externally before its result was checkpointed must use an idempotency key; test the retry/takeover contract and expose an explicit `unknown`/retryable error rather than silently duplicating a request.
- **Typed template interpolation:** exact object/array placeholders stay typed, embedded objects fail, URL components encode, and HTTP bodies stay structured; test all four in the template task.
- **Fail-fast with concurrent scenes:** active scenes are cancelled, pending scenes become `blocked`, and completed results remain; test the scheduler task with one slow sibling.
- **Host capability mismatch:** validation must report a stable `missing_capability` path before execution; test the binding-resolution task with a Python adapter missing an Agent or builtin.

---

## File Map

### Create: portable contract and validation

- `src/fivcplayground/plays/__init__.py` — public exports and factory entry points.
- `src/fivcplayground/plays/types.py` — `PlayDefinition`, `PlayScene`, `PlayCue`, `PlayCondition`, `PlayRetry`, `PlayLimits`, `PlaySchema`, `PlayRun`, `PlaySceneRun`, `PlayResult`, `PlayArtifactRef`, `PlayError`, `PlayPatch`.
- `src/fivcplayground/plays/errors.py` — stable validation/runtime error codes and `PlayValidationIssue`.
- `src/fivcplayground/plays/validation.py` — format, graph, schema, capability-reference, and field validation.
- `src/fivcplayground/plays/templates.py` — portable path lookup and typed template expansion.
- `src/fivcplayground/plays/bindings.py` — `PlayBindingSet` and host-capability resolution protocol.

### Create: execution and persistence

- `src/fivcplayground/plays/execution.py` — `PlayRuntime`, `PlayRunHandle`, scene executor protocols, and execution event types.
- `src/fivcplayground/plays/scheduler.py` — pure scheduling decisions and state transitions.
- `src/fivcplayground/plays/local.py` — `PlayPythonLocalRuntime`, local handle, concurrency/cancellation implementation.
- `src/fivcplayground/plays/repositories.py` — repository protocols for definitions, runs, and patches.
- `src/fivcplayground/plays/file_repositories.py` — development file repository adapters with atomic writes.
- `src/fivcplayground/plays/durable.py` — `PlayPythonDurableRuntime`, durable engine seam, run attach/claim semantics.
- `src/fivcplayground/plays/temporal.py` — optional Temporal Worker/Workflow/Activity adapter.
- `src/fivcplayground/plays/skill_conversion.py` — explicit Skill-to-Play draft conversion and unmapped-field report.

### Create: portable fixtures and tests

- `schemas/play-v1.schema.json` — language-neutral JSON Schema for the public definition format.
- `tests/plays/fixtures/play-v1/` — valid and invalid JSON/YAML fixtures shared by Python tests and future Go/DSH adapters.
- `tests/plays/test_types.py`
- `tests/plays/test_validation.py`
- `tests/plays/test_templates.py`
- `tests/plays/test_bindings.py`
- `tests/plays/test_scheduler.py`
- `tests/plays/test_local_runtime.py`
- `tests/plays/test_repositories.py`
- `tests/plays/test_durable_runtime.py`
- `tests/plays/test_skill_conversion.py`

### Modify

- `pyproject.toml` — add only the optional Temporal extra and package data for `schemas/play-v1.schema.json`, if the existing packaging configuration excludes it.
- `docs/superpowers/specs/2026-12-17-play-portable-workflow-design.md` — update implementation status and any behavior discovered by compatibility tests; do not change the approved contract silently.

---

## Task 1: Freeze the `play/v1` wire contract

**Files:**
- Create: `src/fivcplayground/plays/types.py`
- Create: `schemas/play-v1.schema.json`
- Create: `src/fivcplayground/plays/__init__.py`
- Test: `tests/plays/test_types.py`
- Test: `tests/plays/fixtures/play-v1/` fixtures

**Interfaces:**
- Produces Pydantic models with the exact public names and fields from spec Section 6.
- Produces JSON round-trip methods through `model_dump(mode="json")` / `model_validate()`.
- Produces `schemas/play-v1.schema.json` accepted by standard JSON Schema validators.

- [ ] **Step 1: Write failing model and round-trip tests**

Test `PlayDefinition` accepts the minimum single-scene `play/v1` document, rejects unknown top-level fields, preserves `PlayResult.value` as object/array/number/null, and round-trips through JSON without Python-specific values. Test all public classes begin with `Play` except JSON type aliases.

- [ ] **Step 2: Run the focused tests and verify they fail**

Run: `pytest tests/plays/test_types.py -q`
Expected: FAIL because `fivcplayground.plays` and the schema do not exist.

- [ ] **Step 3: Implement the Pydantic contract and JSON Schema**

Use discriminated validation by `PlayScene.type` at the contract level only where it improves error messages; keep `PlayScene.config` as JSON data and put host-specific parsing behind adapters. Use `default_factory` for every mutable collection. Make `version` optional for drafts and preserve the exact `format: play/v1` value.

- [ ] **Step 4: Run the focused tests and schema validation**

Run: `pytest tests/plays/test_types.py -q`
Expected: PASS.

- [ ] **Step 5: Commit the contract**

```bash
git add src/fivcplayground/plays schemas/play-v1.schema.json tests/plays/test_types.py tests/plays/fixtures/play-v1
git commit -m "feat: add portable play v1 contract"
```

---

## Task 2: Implement validation, bindings, and typed templates

**Files:**
- Create: `src/fivcplayground/plays/errors.py`
- Create: `src/fivcplayground/plays/validation.py`
- Create: `src/fivcplayground/plays/templates.py`
- Create: `src/fivcplayground/plays/bindings.py`
- Test: `tests/plays/test_validation.py`
- Test: `tests/plays/test_templates.py`
- Test: `tests/plays/test_bindings.py`

**Interfaces:**
- `validate_play_definition(definition: PlayDefinition, *, bindings: PlayBindingSet | None = None) -> list[PlayValidationIssue]`
- `resolve_play_path(document: dict[str, JsonValue], path: str) -> tuple[bool, JsonValue]`
- `render_play_value(value: JsonValue, inputs: dict[str, JsonValue]) -> JsonValue`
- `render_play_mapping(value: JsonValue, inputs: dict[str, JsonValue], *, field_kind: str) -> JsonValue`
- `PlayBindingSet.resolve_agent(ref: str)`, `.resolve_builtin(ref: str)`, and `.check(definition)` with stable `missing_capability` errors.

- [ ] **Step 1: Write failing validation tests**

Cover duplicate IDs, self-edges, cycles, unknown scene references, invalid paths, unknown scene types, `retry.max_attempts < 1`, non-idempotent retry, invalid output references, and missing capability bindings. Assert stable error codes and paths.

- [ ] **Step 2: Write failing template tests**

Cover:

- `"{{input.user}}"` resolving to an object unchanged.
- `"{{input.count}}"` resolving to a number unchanged.
- `"Report {{input.title}}"` resolving to a string.
- Embedded object/array raising `template_type_mismatch`.
- URL values being percent-encoded.
- HTTP body object/array values remaining structured.
- `{{{{` and `}}}}` producing literal braces.

- [ ] **Step 3: Write failing binding tests**

Provide a fake binding set with one Agent and one builtin, then assert missing references are reported before execution and never cause a scene to start.

- [ ] **Step 4: Run the focused tests to verify they fail**

Run: `pytest tests/plays/test_validation.py tests/plays/test_templates.py tests/plays/test_bindings.py -q`
Expected: FAIL because the validators, renderer, and binding seam do not exist.

- [ ] **Step 5: Implement graph validation and path resolution**

Use a topological sort for cycle detection. Validate data references against declared input names and scene IDs, and reject a scene reference that is not a transitive predecessor. Keep validation side-effect free.

- [ ] **Step 6: Implement typed template rendering**

Recognize an exact placeholder only when the entire scalar equals one `{{path}}`. For embedded strings, permit scalar values only. Apply field-specific URL/query/header/body rules in `render_play_mapping`; do not delegate to Python format strings.

- [ ] **Step 7: Implement binding resolution**

Keep bindings host-owned. `PlayBindingSet.check()` returns all missing capabilities with path, required ref, and adapter name; it does not import Agent SDKs or load credentials.

- [ ] **Step 8: Run focused tests**

Run: `pytest tests/plays/test_validation.py tests/plays/test_templates.py tests/plays/test_bindings.py -q`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add src/fivcplayground/plays/errors.py src/fivcplayground/plays/validation.py src/fivcplayground/plays/templates.py src/fivcplayground/plays/bindings.py tests/plays/test_validation.py tests/plays/test_templates.py tests/plays/test_bindings.py
git commit -m "feat: validate play graphs and typed templates"
```

---

## Task 3: Add deterministic scheduler semantics

**Files:**
- Create: `src/fivcplayground/plays/scheduler.py`
- Test: `tests/plays/test_scheduler.py`

**Interfaces:**
- `PlayScheduler(definition: PlayDefinition, run: PlayRun)`
- `PlayScheduler.ready_scenes() -> list[str]`
- `PlayScheduler.start_scene(scene_id: str, inputs: dict[str, JsonValue]) -> None`
- `PlayScheduler.finish_scene(scene_id: str, result: PlayResult | None, error: PlayError | None) -> None`
- `PlayScheduler.cancel(reason: PlayError) -> list[str]`
- `PlayScheduler.is_terminal() -> bool`

- [ ] **Step 1: Write failing scheduler tests**

Test ordered entry scenes, dependency completion, conditional skipping, required/optional input handling, max-parallel admission, retry eligibility, and fail-fast with one running sibling. Assert completed results remain, running scenes are cancelled, and pending/ready scenes become `blocked`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/plays/test_scheduler.py -q`
Expected: FAIL because `PlayScheduler` does not exist.

- [ ] **Step 3: Implement pure scheduler transitions**

Keep the scheduler independent of asyncio, Agent SDKs, HTTP, repositories, and clocks except through values supplied by the runtime. Publish a result and scene success atomically from the caller’s perspective by updating `PlayRun.results` and `PlaySceneRun` together.

- [ ] **Step 4: Run tests**

Run: `pytest tests/plays/test_scheduler.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/plays/scheduler.py tests/plays/test_scheduler.py
git commit -m "feat: add play scheduler state transitions"
```

---

## Task 4: Add repositories and local Python execution

**Files:**
- Create: `src/fivcplayground/plays/repositories.py`
- Create: `src/fivcplayground/plays/file_repositories.py`
- Create: `src/fivcplayground/plays/execution.py`
- Create: `src/fivcplayground/plays/local.py`
- Test: `tests/plays/test_repositories.py`
- Test: `tests/plays/test_local_runtime.py`

**Interfaces:**
- `PlayDefinitionRepository.create_async(definition) -> PlayDefinition`
- `PlayDefinitionRepository.get_async(definition_id, version=None) -> PlayDefinition | None`
- `PlayRunRepository.create_async(run) -> None`
- `PlayRunRepository.get_async(run_id) -> PlayRun | None`
- `PlayRunRepository.save_async(run, *, expected_revision: int) -> None`
- `PlayRuntime.start_async(...) -> PlayRunHandle`
- `PlayRunHandle.wait_async() -> PlayRun`
- `PlayRunHandle.get_async() -> PlayRun`
- `PlayRunHandle.cancel_async(reason: str | None = None) -> None`

- [ ] **Step 1: Write failing repository tests**

Test definition version allocation, immutable historical definitions, atomic run replacement, optimistic revision conflict, and patch/run JSON persistence. Use a temporary `OutputDir` and never access files directly from tests.

- [ ] **Step 2: Write failing local runtime tests**

Use fake Agent, builtin, and HTTP adapters. Test a two-scene run, typed inputs, concurrency limit, timeout, cancellation, retry delay, result projection, and the documented limitation that a new process cannot attach to the local runtime.

- [ ] **Step 3: Run focused tests to verify they fail**

Run: `pytest tests/plays/test_repositories.py tests/plays/test_local_runtime.py -q`
Expected: FAIL because repositories and runtime do not exist.

- [ ] **Step 4: Implement async repository ABCs and atomic file adapters**

Use the project’s repository conventions and `*_async()` methods. File writes must use a temporary sibling file plus atomic replacement; revision checks happen before replacement. Definition versions are append-only.

- [ ] **Step 5: Implement `PlayPythonLocalRuntime`**

Use `asyncio` tasks, `PlayScheduler`, explicit Agent/builtin/HTTP adapters, and `PlayRunRepository` checkpoints. Convert adapter results to `PlayResult`; do not let SDK objects escape. Apply fail-fast cancellation exactly once and persist terminal scene states.

- [ ] **Step 6: Run focused tests**

Run: `pytest tests/plays/test_repositories.py tests/plays/test_local_runtime.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/fivcplayground/plays/repositories.py src/fivcplayground/plays/file_repositories.py src/fivcplayground/plays/execution.py src/fivcplayground/plays/local.py tests/plays/test_repositories.py tests/plays/test_local_runtime.py
git commit -m "feat: add local play runtime and repositories"
```

---

## Task 5: Add durable cross-process runtime seam and Temporal adapter

**Files:**
- Create: `src/fivcplayground/plays/durable.py`
- Create: `src/fivcplayground/plays/temporal.py`
- Modify: `pyproject.toml`
- Test: `tests/plays/test_durable_runtime.py`

**Interfaces:**
- `PlayDurableEngine.start_async(definition, input, run_id=None) -> PlayRunHandle`
- `PlayDurableEngine.attach_async(run_id) -> PlayRunHandle`
- `PlayDurableEngine.take_over_async(run_id) -> None`
- `PlayPythonDurableRuntime(PlayRuntime)`
- `PlayRunHandle.take_over_async() -> None`
- `PlayDurableCheckpoint` with run ID, scene ID, attempt, idempotency key, status, and result reference.

- [ ] **Step 1: Write failing fake-engine tests**

Test that process B can attach to a run started by process A, query the last checkpoint, claim an expired lease, cancel the run, and avoid re-executing scenes already marked succeeded. Test an in-flight side effect produces a stable idempotency key and an explicit retryable/unknown outcome.

- [ ] **Step 2: Run durable tests to verify they fail**

Run: `pytest tests/plays/test_durable_runtime.py -q`
Expected: FAIL because the durable engine seam does not exist.

- [ ] **Step 3: Implement durable runtime contracts and takeover rules**

Separate business `PlayRun` projection from engine history. A takeover must acquire ownership before scheduling new work, rehydrate completed scene states, and resume only pending/blocked-by-recovery work. A scene whose external side effect outcome is unknown must not be silently replayed without an idempotency key or explicit policy.

- [ ] **Step 4: Add the optional Temporal dependency**

Add a narrowly scoped optional extra, for example `temporal = ["temporalio>=..."]`, without changing the base install. Do not import `temporalio` at module import time; fail with a structured `missing_optional_dependency` error when the adapter is selected without the extra.

- [ ] **Step 5: Implement `PlayTemporalWorkflow` and `PlayTemporalActivities`**

Keep Workflow code deterministic: graph decisions and scheduler transitions only. Put Agent calls, HTTP calls, builtin execution, repository projections, and credential access in Activities. Configure `max_attempts=1` when Play retry policy says one attempt; pass stable scene/attempt idempotency keys to side-effecting Activities. Map Temporal cancellation and timeout to Play statuses.

- [ ] **Step 6: Run durable tests with the fake engine and optional Temporal test environment**

Run: `pytest tests/plays/test_durable_runtime.py -q`
Expected: PASS with the fake engine; if Temporal is installed, the integration subset also passes. Without the extra, the base suite must still collect and pass.

- [ ] **Step 7: Commit**

```bash
git add src/fivcplayground/plays/durable.py src/fivcplayground/plays/temporal.py pyproject.toml tests/plays/test_durable_runtime.py
git commit -m "feat: add durable play runtime seam"
```

---

## Task 6: Add explicit Skill-to-Play conversion drafts

**Files:**
- Create: `src/fivcplayground/plays/skill_conversion.py`
- Test: `tests/plays/test_skill_conversion.py`

**Interfaces:**
- `PlaySkillConversionIssue(BaseModel)` with `code`, `path`, `message`.
- `PlaySkillDraftResult(BaseModel)` with `definition: PlayDefinition | None`, `issues: list[PlaySkillConversionIssue]`.
- `convert_skill_to_play_draft(skill: SkillConfig, *, target_name: str) -> PlaySkillDraftResult`.

- [ ] **Step 1: Write failing conversion tests**

Test a simple finite instruction Skill becomes a draft with an Agent scene and logical capability refs; test `tool_ids`, external `path`, resources, implicit conversation state, and unstructured instructions are reported rather than discarded; test a pure style/instruction Skill returns no executable definition with a clear issue.

- [ ] **Step 2: Run focused tests to verify they fail**

Run: `pytest tests/plays/test_skill_conversion.py -q`
Expected: FAIL because the converter does not exist.

- [ ] **Step 3: Implement conservative conversion**

Never infer a multi-step DAG from prose silently. Generate a single Agent scene only for the explicitly supported finite form, preserve original instructions as a prompt fragment or report them as unmapped, convert tool IDs to logical capability references, and include every dropped/ambiguous field in `issues`.

- [ ] **Step 4: Run tests**

Run: `pytest tests/plays/test_skill_conversion.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/fivcplayground/plays/skill_conversion.py tests/plays/test_skill_conversion.py
git commit -m "feat: add conservative skill to play drafts"
```

---

## Task 7: Publish cross-runtime fixtures and adapter contract documentation

**Files:**
- Modify: `docs/superpowers/specs/2026-12-17-play-portable-workflow-design.md`
- Create: `tests/plays/fixtures/play-v1/README.md`
- Create: `tests/plays/fixtures/play-v1/*.json`
- Create: `docs/superpowers/specs/2026-12-17-play-portable-workflow-compatibility.md`

**Interfaces:**
- Fixtures are plain JSON/YAML and contain expected validation/state/result observations, not Python snapshots.
- Compatibility document defines what a future Go or DSH adapter must match and what it may vary.

- [ ] **Step 1: Write fixture files**

Include minimum single scene, sequential scenes, skipped cue, typed template, HTTP body, timeout, retry, fail-fast, missing capability, illegal cycle, unknown field, and artifact reference fixtures.

- [ ] **Step 2: Add Python fixture runner tests**

Load fixtures through the public `plays` interface and assert stable codes, state transitions, path values, and result JSON types. Do not assert model-generated text.

- [ ] **Step 3: Document adapter conformance**

Document required behavior for `PlayDefinition`, `PlayRun`, `PlayResult`, error codes, templates, takeover, and capability binding. Mark provider-specific behavior such as model choice, token accounting, session history, and UI rendering as non-conformant surface area.

- [ ] **Step 4: Run all Play tests**

Run: `pytest tests/plays -q`
Expected: PASS; the suite remains runnable without the Temporal optional extra, with Temporal-specific tests skipped explicitly when unavailable.

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-12-17-play-portable-workflow-design.md docs/superpowers/specs/2026-12-17-play-portable-workflow-compatibility.md tests/plays/fixtures tests/plays
 git commit -m "docs: publish play v1 adapter fixtures"
```

---

## Spec Coverage Check

- Portable `play/v1` models and JSON Schema: Task 1.
- Stable validation and capability reports: Task 2.
- Typed paths/templates and cross-language escaping: Task 2 and Task 7.
- DAG scheduling, cancellation, fail-fast, retry, timeout: Task 3 and Task 4.
- Single `PlayRun.results` data plane: Tasks 1, 3, and 4.
- Local Python adapter: Task 4.
- Cross-process attach, cancel, takeover, checkpoints: Task 5.
- Temporal production adapter seam: Task 5.
- Skill conversion rules: Task 6.
- DSH and Go portability contract: Task 7.
- Human-approved `PlayPatch`: Contract in Task 1; patch repository/application implementation is intentionally deferred until the durable runtime and fixture contract are stable.

## Deferred After This Plan

- DSH plugin package and live Cordis integration.
- Go parser/runtime implementation.
- Temporal production deployment manifests and Worker operations.
- Full `PlayPatch` repository and approval UI; only the portable patch model is frozen here.
- Automatic Planner-to-Play generation; Skill conversion is conservative and explicit.
