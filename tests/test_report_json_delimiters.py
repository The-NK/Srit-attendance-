import json

import pytest

from portal.ai_provider import _parse_llm_json_lenient


@pytest.mark.parametrize(
    "raw",
    [
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."]},{"heading":"B","paragraphs":["Two."}],"diagram":{},"caption":"C"}]}',
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."],{"heading":"B","paragraphs":["Two."]}],"diagram":{},"caption":"C"}]}',
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."]},{"heading":"B","paragraphs":["Two."]}],"diagram":{},"caption":"C"}]}]]',
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."],"heading":"B","paragraphs":["Two."]}],"diagram":{},"caption":"C"}]}',
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."]},{"heading":"B","paragraphs":["Two."]}},"diagram":{},"caption":"C"}]}',
    ],
)
def test_recover_report_delimiter_errors(raw):
    expected = {
        "pages": [{
            "pageId": 1,
            "sections": [
                {"heading": "A", "paragraphs": ["One."]},
                {"heading": "B", "paragraphs": ["Two."]},
            ],
            "diagram": {},
            "caption": "C",
        }]
    }
    assert _parse_llm_json_lenient(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."]}]}',
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["Unfinished',
        '{"pages":[{"pageId":1,"sections":[{"heading":"A","paragraphs":["One."],"paragraphs":["Two."],"heading":"B","paragraphs":["Three."]}]}]}',
    ],
)
def test_report_delimiter_recovery_rejects_loss_or_truncation(raw):
    with pytest.raises(json.JSONDecodeError):
        _parse_llm_json_lenient(raw)
