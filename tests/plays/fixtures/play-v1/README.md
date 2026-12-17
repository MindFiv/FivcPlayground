# `play/v1` shared fixtures

These fixtures are plain JSON and are intended to be consumed by Python, Go, and DSH adapters. `expected_validation_errors` contains stable error codes; fixture filenames and JSON object ordering have no semantic meaning.

| File | Coverage |
|---|---|
| `minimal.json` | Single builtin scene |
| `sequential.json` | Two scenes with explicit input binding |
| `conditional-skip.json` | Conditional Cue |
| `typed-template.json` | Exact typed placeholder and scalar interpolation |
| `http-body.json` | Structured body and URL-encoded path value |
| `retry-timeout.json` | Retry and timeout declarations |
| `fail-fast.json` | Expected failure/blocked/cancelled outcome |
| `missing-capability.json` | Stable missing capability validation code |
| `illegal-cycle.json` | Cycle rejection |
| `unknown-field.json` | Unknown field rejection |
| `artifact-result.json` | Artifact reference shape |
| `expected-results.json` | JSON result values to preserve without coercion |
