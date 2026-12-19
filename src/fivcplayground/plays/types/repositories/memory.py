from __future__ import annotations

from fivcplayground.plays.types.base import PlayRun
from fivcplayground.plays.types.repositories.base import PlayRunRepository


class PlayMemoryRunRepository(PlayRunRepository):
    def __init__(self) -> None:
        self._runs: dict[str, PlayRun] = {}

    async def create_async(self, run: PlayRun) -> None:
        if run.id in self._runs:
            raise ValueError(f"Run '{run.id}' already exists.")
        self._runs[run.id] = run.model_copy(deep=True)

    async def get_async(self, run_id: str) -> PlayRun | None:
        run = self._runs.get(run_id)
        return run.model_copy(deep=True) if run else None

    async def save_async(self, run: PlayRun, *, expected_revision: int) -> None:
        current = self._runs.get(run.id)
        if current is None:
            raise KeyError(run.id)
        if current.revision != expected_revision:
            raise ValueError("run revision conflict")
        updated = run.model_copy(deep=True)
        updated.revision = expected_revision + 1
        self._runs[run.id] = updated
