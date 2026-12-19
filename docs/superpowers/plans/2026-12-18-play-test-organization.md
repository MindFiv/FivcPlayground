# Play Test Organization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Organize the existing 38 Play tests using the naming and class grouping conventions of the Skills and Backends tests.

**Architecture:** Keep the existing shallow Play test package and versioned JSON fixture location. Give each test module an explicit Play name, group tests by the object being tested, and put schema and portable fixture checks together.

**Tech Stack:** Python, pytest, pytest-asyncio, Ruff.

**Spec:** Current user request: organize the Play tests by referring to other modules; preserve existing behavior and work in the current checkout.

## Global Constraints

- Preserve all 38 tests, their assertions, and async markers.
- Keep production code, dependencies, and JSON fixture contents unchanged.
- Preserve the existing versioned fixture path and pre-existing untracked documents.
- Keep helper functions and fake implementations local to their consuming test module.

## Review Focus

- A test or assertion lost while introducing classes: compare test names, bodies, and decorators with Git HEAD.
- Async tests no longer collected: collect and execute all 38 tests.
- Duplicate pytest module names: use explicit Play filenames and a package initializer; execute the full suite.
- Fixture locations accidentally changed: preserve paths and compare fixture bytes with Git HEAD.
- Schema lookup depends on the shell directory: resolve from the test module and execute the portable contract tests from outside the repository.

---

### Task 1: Align Play test modules and groups

**Files:** Create a package initializer and rename the existing test modules as follows; the schema loading test moves from the types module into the portable contract module.

```text
tests/plays/__init__.py
test_bindings.py         -> test_play_bindings.py
test_durable_runtime.py  -> test_play_durable_runtime.py
test_local_runtime.py    -> test_play_local_runtime.py
test_portable_fixtures.py -> test_play_portable_contract.py
test_repositories.py     -> test_play_file_repositories.py
test_scheduler.py        -> test_play_scheduler.py
test_skill_conversion.py -> test_play_skill_conversion.py
test_templates.py        -> test_play_templates.py
test_types.py            -> test_play_types.py
test_validation.py       -> test_play_validation.py
```

**Interfaces:** Consumes existing standalone test functions and fixture documents. Produces pytest test classes grouped by model, repository, runtime, scheduler, bindings, templates, validation, conversion, and portable contract; existing test function names and bodies are retained, except the schema path becomes relative to the test file.

- [x] Record the existing pytest collection: `.venv/bin/pytest tests/plays --collect-only -q` reports 38 tests.
- [x] Add module descriptions and test classes; keep helper functions and fake classes at module scope.
- [x] Move the schema check into the portable contract tests and derive the schema path from the test module.
- [x] Compare test inventories and normalized AST bodies against Git HEAD; require all 38 original tests and unchanged assertions.
- [x] Run `.venv/bin/pytest tests/plays -q` and `.venv/bin/ruff check tests/plays`.
- [x] Run the portable contract tests from outside the repository, then `.venv/bin/pytest -q` for collection compatibility.
- [x] Review the final diff and report exact verification results. No commit, branch, or push is needed for this cleanup.

**Verification:** All 38 test names, normalized function bodies, async markers, and helpers/fakes preserved; all 13 tracked fixture documents byte-identical. Play tests: 38 passed. Portable contract tests from `/tmp`: 4 passed. Full non-e2e suite: 786 passed, 1 skipped, 1 deselected, 1 existing Google ADK experimental-feature warning. Ruff lint/format and diff whitespace checks passed. Independent read-only review: no Critical, Important, or Minor findings; nothing declined to judge.
