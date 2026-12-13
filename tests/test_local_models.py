import hashlib

import pytest
from pydantic import ValidationError

from bpium_edu.schemas.nli import Prediction
from bpium_edu.services import e5, nli
from bpium_edu.services.onnx import verified
from scripts.evaluate_nli import datasets


def test_file_integrity(tmp_path):
    path = tmp_path / "sample"
    expected = (3, hashlib.sha256(b"abc").hexdigest())
    assert not verified(path, expected)
    path.write_bytes(b"abc")
    assert verified(path, expected)
    for payload in (b"abd", b"abcd"):
        path.write_bytes(payload)
        assert not verified(path, expected)
    for module in (nli, e5):
        assert len(module.REVISION) == 40
        assert all(len(digest) == 64 for _, digest in module.FILES.values())


def test_control_is_balanced_and_disjoint():
    data = datasets()
    assert len(data["pilot"]) == 18
    assert len(data["control"]) == 12
    assert len({q.text for group in data.values() for q, _ in group}) == 30
    for code in nli.load_rubrics():
        pair = [label for item, label in data["control"] if item.code == code]
        assert len(pair) == 2 and all(set(x) == {"0", "1"} for x in zip(*pair, strict=True))


def test_nli_threshold():
    assert Prediction(support=600, neutral=300, conflict=100).label == "support"
    assert Prediction(support=599, neutral=301, conflict=100).label == "review"
    with pytest.raises(ValidationError):
        Prediction(support=1000, neutral=1000, conflict=1000)
