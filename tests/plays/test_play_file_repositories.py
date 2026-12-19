"""Tests for file-backed Play definition and run repositories."""

from datetime import datetime

import pytest

from fivcplayground.plays.file_repositories import (
    PlayFileDefinitionRepository,
    PlayFileRunRepository,
)
from fivcplayground.plays.types import PlayDefinition, PlayRun, PlaySceneRun
from fivcplayground.utils import OutputDir


class TestPlayFileDefinitionRepository:
    @pytest.mark.asyncio
    async def test_definition_repository_allocates_versions_and_preserves_history(
        self, tmp_path
    ):
        repo = PlayFileDefinitionRepository(output_dir=OutputDir(str(tmp_path)))
        first = PlayDefinition(
            format="play/v1",
            id="demo",
            description="first",
            scenes=[{"id": "a", "type": "builtin", "config": {"ref": "a"}}],
        )
        second = first.model_copy(update={"description": "second"})

        saved_first = await repo.create_async(first)
        saved_second = await repo.create_async(second)

        assert saved_first.version == 1
        assert saved_second.version == 2
        assert (await repo.get_async("demo", 1)).description == "first"
        assert (await repo.get_async("demo", 2)).description == "second"


class TestPlayFileRunRepository:
    @pytest.mark.asyncio
    async def test_run_repository_uses_revision_for_atomic_replacement(self, tmp_path):
        repo = PlayFileRunRepository(output_dir=OutputDir(str(tmp_path)))
        run = PlayRun(
            id="run-1",
            definition_id="demo",
            definition_version=1,
            input={},
            input_digest="d",
            status="running",
            scenes={"a": PlaySceneRun(status="pending")},
            started_at=datetime.now(),
        )

        await repo.create_async(run)
        loaded = await repo.get_async("run-1")
        loaded.scenes["a"].status = "ready"
        await repo.save_async(loaded, expected_revision=0)

        assert (await repo.get_async("run-1")).scenes["a"].status == "ready"
        with pytest.raises(ValueError, match="revision"):
            await repo.save_async(loaded, expected_revision=0)
