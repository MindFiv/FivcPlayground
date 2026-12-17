# `play/v1` Compatibility Contract

Status: Initial Python implementation exists; durable Temporal execution and DSH/Go adapters remain incomplete.

- `PlayDefinition` is the portable JSON/YAML source of truth, marked `format: play/v1`.
- All portable values use JSON types; host SDK instances and secrets stay in host bindings.
- Exact `{{path}}` values preserve JSON types. Interpolation into strings accepts scalars only. URL values are encoded; HTTP body JSON structures are preserved.
- All declared capabilities and graph references must validate before execution.
- Successful scene output appears once in `PlayRun.results[scene_id]`.
- Fail-fast cancels active scenes, blocks not-yet-started scenes, preserves completed scene results, then settles the PlayRun.
- Durable adapters must support attach/query/cancel/takeover after process restart, without replaying completed scenes.
- Durable execution does not guarantee exactly-once remote effects. Side-effecting scenes use stable idempotency keys or surface `side_effect_unknown`.
- Python, DSH, and Go may differ in model choice, Agent history, UI, storage, token accounting, and natural-language output. They must agree on the shared fixture behavior and state/error contract.

See `docs/superpowers/specs/2026-12-17-play-portable-workflow-compatibility.md` and `tests/plays/fixtures/play-v1/` for the detailed contract.
