from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fivcplayground.plays.types.repositories.base import (
    PlayDefinitionRepository,
    PlayRunRepository,
)
from fivcplayground.plays.types.base import PlayDefinition, PlayRun
from fivcplayground.utils import OutputDir


def _atomic_write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _read(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


class PlayFileDefinitionRepository(PlayDefinitionRepository):
    def __init__(self, output_dir: OutputDir | None = None) -> None:
        self.base_path = Path(str(output_dir or OutputDir())) / "plays" / "definitions"

    async def create_async(self, definition: PlayDefinition) -> PlayDefinition:
        definition_dir = self.base_path / definition.id
        definition_dir.mkdir(parents=True, exist_ok=True)
        versions = [
            int(path.stem)
            for path in definition_dir.glob("*.json")
            if path.stem.isdigit()
        ]
        version = max(versions, default=0) + 1
        saved = definition.model_copy(update={"version": version})
        _atomic_write(definition_dir / f"{version}.json", saved.model_dump(mode="json"))
        return saved

    async def get_async(
        self, definition_id: str, version: int | None = None
    ) -> PlayDefinition | None:
        definition_dir = self.base_path / definition_id
        if version is None:
            versions = [
                int(path.stem)
                for path in definition_dir.glob("*.json")
                if path.stem.isdigit()
            ]
            version = max(versions, default=0) or None
        if version is None:
            return None
        data = _read(definition_dir / f"{version}.json")
        return PlayDefinition.model_validate(data) if data else None


class PlayFileRunRepository(PlayRunRepository):
    def __init__(self, output_dir: OutputDir | None = None) -> None:
        self.base_path = Path(str(output_dir or OutputDir())) / "plays" / "runs"

    def _path(self, run_id: str) -> Path:
        return self.base_path / f"{run_id}.json"

    async def create_async(self, run: PlayRun) -> None:
        if self._path(run.id).exists():
            raise ValueError(f"Run '{run.id}' already exists.")
        _atomic_write(self._path(run.id), run.model_dump(mode="json"))

    async def get_async(self, run_id: str) -> PlayRun | None:
        data = _read(self._path(run_id))
        return PlayRun.model_validate(data) if data else None

    async def save_async(self, run: PlayRun, *, expected_revision: int) -> None:
        current = await self.get_async(run.id)
        if current is None:
            raise KeyError(run.id)
        if current.revision != expected_revision:
            raise ValueError("run revision conflict")
        saved = run.model_copy(deep=True)
        saved.revision = expected_revision + 1
        _atomic_write(self._path(run.id), saved.model_dump(mode="json"))
