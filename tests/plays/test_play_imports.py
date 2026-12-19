"""Tests for Play contract imports and compatibility with existing entry points."""

import importlib
import subprocess
import sys

import pytest


class TestPlayImports:
    @pytest.mark.parametrize(
        ("legacy_path", "canonical_path", "names"),
        [
            (
                "fivcplayground.plays.execution",
                "fivcplayground.plays.types.base",
                ["PlayDefinition", "PlayError", "PlayResult", "PlayRun", "PlayScene"],
            ),
            (
                "fivcplayground.plays.durable",
                "fivcplayground.plays.types.base",
                ["PlayDefinition", "PlayError", "PlayResult"],
            ),
            (
                "fivcplayground.plays.repositories",
                "fivcplayground.plays.types.base",
                ["PlayDefinition", "PlayPatch", "PlayRun"],
            ),
            (
                "fivcplayground.plays.file_repositories",
                "fivcplayground.plays.types.base",
                ["PlayDefinition", "PlayRun"],
            ),
            (
                "fivcplayground.plays.file_repositories",
                "fivcplayground.plays.types.repositories.base",
                ["PlayDefinitionRepository", "PlayRunRepository"],
            ),
            (
                "fivcplayground.plays",
                "fivcplayground.plays.types.base",
                ["PlayDefinition", "PlayResult", "PlayRun", "PlayPatch"],
            ),
            (
                "fivcplayground.plays.execution",
                "fivcplayground.plays.types.execution",
                [
                    "PlayRuntime",
                    "PlayRunHandle",
                    "PlaySceneExecutor",
                    "PlaySceneCallback",
                ],
            ),
            (
                "fivcplayground.plays.durable",
                "fivcplayground.plays.types.durable",
                ["PlayDurableCheckpoint", "PlayDurableEngine"],
            ),
            (
                "fivcplayground.plays.errors",
                "fivcplayground.plays.types.errors",
                ["PlayValidationIssue", "PlayTemplateError"],
            ),
            (
                "fivcplayground.plays.repositories",
                "fivcplayground.plays.types.repositories.base",
                [
                    "PlayDefinitionRepository",
                    "PlayRunRepository",
                    "PlayPatchRepository",
                ],
            ),
            (
                "fivcplayground.plays.repositories",
                "fivcplayground.plays.types.repositories.memory",
                ["PlayMemoryRunRepository"],
            ),
            (
                "fivcplayground.plays.file_repositories",
                "fivcplayground.plays.types.repositories.files",
                ["PlayFileDefinitionRepository", "PlayFileRunRepository"],
            ),
        ],
    )
    def test_existing_imports_preserve_type_identity(
        self, legacy_path, canonical_path, names
    ):
        legacy = importlib.import_module(legacy_path)
        canonical = importlib.import_module(canonical_path)

        for name in names:
            assert getattr(legacy, name) is getattr(canonical, name)

    def test_contract_imports_do_not_load_implementations(self):
        script = """
import sys
from fivcplayground.plays.types import (
    PlayDefinition, PlayRuntime, PlayRunRepository, PlayDurableEngine,
    PlayValidationIssue,
)
from fivcplayground.plays.types.repositories.base import PlayDefinitionRepository
for name in (
    'fivcplayground.plays.local',
    'fivcplayground.plays.durable',
    'fivcplayground.plays.types.repositories.files',
    'fivcplayground.plays.types.repositories.memory',
    'temporalio',
):
    assert name not in sys.modules, name
"""
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, check=False
        )

        assert result.returncode == 0, result.stderr
