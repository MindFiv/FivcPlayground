import inspect
import json
from typing import get_type_hints

import pytest

from fivcplayground.plays.types import (
    PlayArtifactRef,
    PlayCondition,
    PlayCue,
    PlayDefinition,
    PlayError,
    PlayLimits,
    PlayPatch,
    PlayResult,
    PlayRetry,
    PlayScene,
    PlaySceneRun,
    PlaySchema,
    PlayRun,
)


def test_minimal_play_definition_round_trips_as_json():
    document = {
        "format": "play/v1",
        "id": "hello",
        "scenes": [
            {
                "id": "welcome",
                "type": "builtin",
                "config": {"ref": "const", "arguments": {"value": "hi"}},
            }
        ],
    }

    definition = PlayDefinition.model_validate(document)
    encoded = definition.model_dump(mode="json")
    restored = PlayDefinition.model_validate(encoded)

    assert restored.id == "hello"
    assert restored.format == "play/v1"
    assert restored.scenes[0].type == "builtin"
    assert json.loads(json.dumps(encoded)) == encoded


def test_definition_rejects_unknown_top_level_fields():
    with pytest.raises(ValueError):
        PlayDefinition.model_validate(
            {
                "format": "play/v1",
                "id": "hello",
                "scenes": [],
                "unknown": True,
            }
        )


def test_play_result_preserves_json_value_types():
    values = [{"name": "Ada"}, [1, 2], 3, True, None]

    for value in values:
        result = PlayResult(value=value)
        restored = PlayResult.model_validate(result.model_dump(mode="json"))
        assert restored.value == value


def test_public_models_use_play_prefix():
    public_models = [
        PlayArtifactRef,
        PlayCondition,
        PlayCue,
        PlayDefinition,
        PlayError,
        PlayLimits,
        PlayPatch,
        PlayResult,
        PlayRetry,
        PlayScene,
        PlaySceneRun,
        PlaySchema,
        PlayRun,
    ]

    assert all(model.__name__.startswith("Play") for model in public_models)


def test_schema_fixture_can_load():
    from pathlib import Path

    schema_path = Path("schemas/play-v1.schema.json")
    assert schema_path.exists()
    schema = json.loads(schema_path.read_text())
    assert schema["$id"] == "https://fivcplayground.dev/schemas/play-v1.schema.json"
    assert schema["properties"]["format"]["const"] == "play/v1"
