# Play Module Organization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Separate Play foundational models and interfaces from implementations, following agents/tools/models.

**Architecture:** Convert plays/types.py into a types package. Keep runtime protocols in types/execution.py, durable contracts in types/durable.py and error types in types/errors.py. Follow sibling modules with types/repositories/{base,files,memory}.py. Concrete runtime, scheduler, bindings and validation stay at domain level. Existing import paths remain compatible through explicit re-exports.

**Tech Stack:** Python 3.11+, Pydantic, pytest, Ruff.

**Spec:** Direct user request to organize src/fivcplayground/plays using agents, tools and models as references; prior authorization to implement in the current directory.

## Global Constraints

- Work in current directory; no commit, push or worktree.
- Change only the Play domain and its tests, plus this plan.
- Preserve existing pending test reorganization and unrelated documents.
- Keep all model fields, validation, execution and persistence behavior unchanged.
- Keep new APIs async-first; do not change ToolBackend.

## Review Focus

- Existing and canonical imports must refer to identical classes.
- Importing contracts must not import concrete runtimes or storage implementations.
- Repositories must continue implementing the same abstract interfaces.
- Pydantic schema and fixture validation must remain unchanged.
- Durable contracts must not require the optional Temporal SDK.

### Task 1: Separate contracts and implementations

**Files:** Create plays/types/{__init__,base,execution,durable,errors}.py and plays/types/repositories/{__init__,base,files,memory}.py; replace plays/types.py; adjust plays/{execution,errors,repositories,file_repositories,durable,local,bindings,validation,templates}.py. Add tests/plays/test_play_imports.py.

**Interfaces:** Preserve every existing public class and signature. Canonical contracts are exported by plays.types, repository interfaces by plays.types.repositories.base, storage implementations by their files/memory modules. Legacy modules re-export the same objects.

- [x] Add import compatibility tests for canonical/legacy class identity, repository inheritance, contract import isolation and JSON schema preservation.
- [x] Run those tests and confirm the new package paths fail before implementation.
- [x] Move existing definitions without behavioral edits, split mixed modules, and update implementation imports to canonical paths.
- [x] Run Play tests and Ruff for changed files.
- [x] Run full non-e2e regression and inspect final diff; obtain an independent review.
- [x] Retain all changes uncommitted, as authorized.
