# `play/v1` Adapter Compatibility

This document defines the observable contract for Python, DSH, Go, and future Play adapters. The shared source of truth is `PlayDefinition` encoded as JSON-compatible YAML/JSON. Host-specific configuration and secrets remain outside the definition.

## Required to conform

An adapter claiming `play/v1` support must:

1. Parse and validate `format: play/v1`, reject unknown fields, and report errors with stable `code` and JSON-path-like `path` values.
2. Validate scene IDs, Cue endpoints, cycles, paths, retry rules, and all declared capability bindings before starting any scene.
3. Preserve JSON types at exact placeholder values. Embedded string interpolation accepts scalar values only. URL components are encoded; HTTP bodies preserve JSON structures.
4. Apply the same supported comparison operators with JSON equality and numeric-only ordering comparisons. Missing paths yield false for ordinary comparisons and deterministic `exists`/`not_exists` behavior.
5. Maintain `PlayRun.scenes` execution state and store a successful result exactly once in `PlayRun.results[scene_id]`.
6. Apply fail-fast: cancel active scenes, mark unstarted scenes `blocked`, preserve completed results, and finish the run after active work has settled.
7. Use stable idempotency keys for side-effecting Activity attempts and make ambiguous outcomes explicit; do not claim exactly-once side effects.
8. Persist enough execution history for a new process/Worker to attach, query, cancel, claim ownership, and recover a run without re-executing already completed scenes.
9. Serialize only JSON-compatible public data. SDK objects, credentials, native exceptions, and local filesystem paths are not portable result values.
10. Run the shared fixtures in `tests/plays/fixtures/play-v1/` and match expected error codes, state transitions, and result types.

## Allowed to vary by adapter

These values are environment-specific and are not part of cross-runtime equivalence:

- Which model/provider implements a logical Agent reference.
- Prompt rendering details not specified by the portable schema.
- Agent session history and memory policy.
- Tool implementation, tool output quality, token usage, latency, and model-generated natural language.
- User interface, progress rendering, storage implementation, deployment topology, and Worker scaling.
- Artifact URI scheme, provided references remain resolvable to the adapter that owns them.

## Idempotency and recovery

Durable execution does not make external side effects exactly once. A Worker can be terminated after a remote server processed a request but before the Activity result was committed. Each side-effecting scene receives a stable key:

```text
play:<run_id>:<scene_id>:<attempt>
```

If the external system supports idempotency keys, adapters must pass it. Otherwise an ambiguous recovery must be surfaced as `side_effect_unknown` and follow explicit policy; silently retrying can duplicate the action.

## DSH adapter notes

A DSH plugin may expose `play_run`, `play_get`, and `play_cancel` tools or an equivalent user-facing surface. It may use DSH workflow engine internals for scheduling, but translated JavaScript is transient implementation detail, never the stored Play definition. It must not add unsupported Session event types; run projections belong in supported session/job records or plugin-owned durable storage.

## Go adapter notes

The Go adapter should consume the same JSON Schema and fixtures. It need not reproduce Pydantic classes or FivcPlayground repositories. Conformance is established by observed JSON, stable error codes, and run state transitions.

## Current implementation status

The Python v1 code currently provides the contract models, local scheduler/runtime, file repositories, template and graph validation, a durable runtime interface, and conservative Skill conversion. `PlayTemporalRuntime` is only a lazy entry point; it does not yet implement Temporal Workflows/Activities. DSH and Go adapters are not implemented. Therefore this document is the target conformance contract, not a claim that all adapters already conform.
