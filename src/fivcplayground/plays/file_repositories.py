"""Compatibility exports for file-backed Play repositories."""

from fivcplayground.plays.types import PlayDefinition, PlayRun
from fivcplayground.plays.types.repositories.base import (
    PlayDefinitionRepository,
    PlayRunRepository,
)
from fivcplayground.plays.types.repositories.files import (
    PlayFileDefinitionRepository,
    PlayFileRunRepository,
)

__all__ = [
    "PlayDefinition",
    "PlayRun",
    "PlayDefinitionRepository",
    "PlayRunRepository",
    "PlayFileDefinitionRepository",
    "PlayFileRunRepository",
]
