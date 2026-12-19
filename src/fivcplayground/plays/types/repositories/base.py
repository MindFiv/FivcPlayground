from __future__ import annotations

from abc import ABC, abstractmethod

from fivcplayground.plays.types.base import PlayDefinition, PlayPatch, PlayRun


class PlayDefinitionRepository(ABC):
    @abstractmethod
    async def create_async(self, definition: PlayDefinition) -> PlayDefinition: ...

    @abstractmethod
    async def get_async(
        self, definition_id: str, version: int | None = None
    ) -> PlayDefinition | None: ...


class PlayRunRepository(ABC):
    @abstractmethod
    async def create_async(self, run: PlayRun) -> None: ...

    @abstractmethod
    async def get_async(self, run_id: str) -> PlayRun | None: ...

    @abstractmethod
    async def save_async(self, run: PlayRun, *, expected_revision: int) -> None: ...


class PlayPatchRepository(ABC):
    @abstractmethod
    async def create_async(self, patch: PlayPatch) -> None: ...
