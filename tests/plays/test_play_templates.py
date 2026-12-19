"""Tests for typed Play templates and HTTP field rendering."""

import pytest

from fivcplayground.plays.templates import (
    PlayTemplateError,
    render_play_mapping,
    render_play_value,
)


INPUTS = {
    "input": {
        "user": {"name": "Ada", "roles": ["admin"]},
        "count": 3,
        "title": "Annual report",
        "user_id": "a/b c",
    }
}


class TestPlayTemplates:
    def test_exact_placeholder_preserves_object_and_number_types(self):
        assert render_play_value("{{input.user}}", INPUTS) == INPUTS["input"]["user"]
        assert render_play_value("{{input.count}}", INPUTS) == 3

    def test_embedded_scalar_placeholder_returns_string(self):
        assert (
            render_play_value("Report {{input.title}} #{{input.count}}", INPUTS)
            == "Report Annual report #3"
        )

    def test_embedded_object_is_rejected(self):
        with pytest.raises(PlayTemplateError) as exc_info:
            render_play_value("Review {{input.user}}", INPUTS)

        assert exc_info.value.code == "template_type_mismatch"

    def test_url_placeholder_is_encoded(self):
        assert (
            render_play_mapping(
                "https://example.test/users/{{input.user_id}}",
                INPUTS,
                field_kind="url",
            )
            == "https://example.test/users/a%2Fb%20c"
        )

    def test_http_body_preserves_nested_json_types(self):
        body = render_play_mapping(
            {"user": "{{input.user}}", "count": "{{input.count}}"},
            INPUTS,
            field_kind="body",
        )

        assert body == {"user": INPUTS["input"]["user"], "count": 3}

    def test_literal_braces_can_be_escaped(self):
        assert render_play_value("{{{{input.title}}}}", INPUTS) == "{{input.title}}"
