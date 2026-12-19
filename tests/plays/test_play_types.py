"""Tests for Play definition, result, and public model contracts."""

import json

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


class TestPlayDefinition:
    def test_minimal_play_definition_round_trips_as_json(self):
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

    def test_definition_rejects_unknown_top_level_fields(self):
        with pytest.raises(ValueError):
            PlayDefinition.model_validate(
                {
                    "format": "play/v1",
                    "id": "hello",
                    "scenes": [],
                    "unknown": True,
                }
            )


class TestPlayResult:
    def test_play_result_preserves_json_value_types(self):
        values = [{"name": "Ada"}, [1, 2], 3, True, None]

        for value in values:
            result = PlayResult(value=value)
            restored = PlayResult.model_validate(result.model_dump(mode="json"))
            assert restored.value == value


class TestPlayPublicModels:
    def test_public_models_use_play_prefix(self):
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
