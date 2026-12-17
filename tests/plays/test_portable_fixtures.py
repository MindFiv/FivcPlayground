import json
from pathlib import Path


from fivcplayground.plays.bindings import PlayBindingSet
from fivcplayground.plays.types import PlayDefinition, PlayResult
from fivcplayground.plays.validation import validate_play_definition

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "play-v1"


def test_portable_fixture_definitions_validate_as_expected():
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
        bindings = PlayBindingSet(agents={}, builtins={}) if "missing_capability" in expected else None
        codes = {
            issue.code
            for issue in validate_play_definition(definition, bindings=bindings)
        }
        assert codes >= expected, path.name


def test_typed_result_fixture_round_trips_without_string_coercion():
    payload = json.loads((FIXTURE_DIR / "expected-results.json").read_text())
    for value in payload["values"]:
        restored = PlayResult.model_validate({"value": value})
        assert restored.value == value


def test_fixture_documents_are_plain_json():
    for path in FIXTURE_DIR.glob("*.json"):
        json.loads(path.read_text())
