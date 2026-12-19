"""Tests for the portable Play schema and shared JSON fixtures."""

import json
from pathlib import Path


from fivcplayground.plays.bindings import PlayBindingSet
from fivcplayground.plays.types import PlayDefinition, PlayResult
from fivcplayground.plays.validation import validate_play_definition

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "play-v1"
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "play-v1.schema.json"


class TestPlayPortableContract:
    def test_schema_fixture_can_load(self):
        schema_path = SCHEMA_PATH
        assert schema_path.exists()
        schema = json.loads(schema_path.read_text())
        assert schema["$id"] == "https://fivcplayground.dev/schemas/play-v1.schema.json"
        assert schema["properties"]["format"]["const"] == "play/v1"

    def test_portable_fixture_definitions_validate_as_expected(self):
        for path in sorted(FIXTURE_DIR.glob("*.json")):
            if path.name.startswith("expected-"):
                continue
            payload = json.loads(path.read_text())
            if "definition" not in payload:
                continue
            expected = set(payload.get("expected_validation_errors", []))
            try:
                definition = PlayDefinition.model_validate(payload["definition"])
            except ValueError:
                assert "unknown_field" in expected, path.name
                continue
            bindings = (
                PlayBindingSet(agents={}, builtins={})
                if "missing_capability" in expected
                else None
            )
            codes = {
                issue.code
                for issue in validate_play_definition(definition, bindings=bindings)
            }
            assert codes >= expected, path.name

    def test_typed_result_fixture_round_trips_without_string_coercion(self):
        payload = json.loads((FIXTURE_DIR / "expected-results.json").read_text())
        for value in payload["values"]:
            restored = PlayResult.model_validate({"value": value})
            assert restored.value == value

    def test_fixture_documents_are_plain_json(self):
        for path in FIXTURE_DIR.glob("*.json"):
            json.loads(path.read_text())
