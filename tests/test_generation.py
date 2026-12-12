import json

import pytest

from bpium_edu.schemas.generation import parse_draft

TASK = {
    "prompt": "Что хранит поле связи?",
    "options": ["Ссылку", "Только текст", "Копию каталога"],
    "correct_index": 0,
    "explanation": "Поле ссылается на запись другого каталога.",
}


def test_only_single_enclosing_markdown_fence_is_tolerated():
    raw = json.dumps(TASK, ensure_ascii=False)
    assert parse_draft(raw) == parse_draft(f"```json\n{raw}\n```")
    for bad in [raw + raw, "Ответ: " + raw, f"```json\n{raw}\n```\nпояснение", "x" * 16001]:
        with pytest.raises(ValueError):
            parse_draft(bad)


@pytest.mark.parametrize(
    "changes",
    [
        {"correct_index": True},
        {"correct_index": "0"},
        {"correct_index": 3},
        {"options": ["Да", " да "]},
        {"options": [" ", "ответ"]},
        {"prompt": " "},
        {"explanation": ""},
        {"status": "APPROVED"},
        {"source_url": "https://example.com"},
    ],
)
def test_bad_keys_or_model_supplied_metadata_rejected(changes):
    with pytest.raises(ValueError):
        parse_draft(json.dumps({**TASK, **changes}))
