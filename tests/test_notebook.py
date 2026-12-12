"""Run offline checks of the actual Colab data and prompt cells, without CUDA."""

import io
import json
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def test_colab_pilot_contract_and_holdout():
    notebook = json.loads((ROOT / "notebooks/Bpium_Edu_QLoRA.ipynb").read_text(encoding="utf-8"))
    namespace = {}
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        assert cell["outputs"] == []
        code = compile("".join(cell["source"]), cell["id"], "exec")
        if cell["id"] in {"bpium-3", "bpium-4"}:
            raw = (ROOT / "content/foundation.json").read_bytes()
            with patch("urllib.request.urlopen", return_value=io.BytesIO(raw)):
                exec(code, namespace)
    for row in namespace["parts"]["test"]:
        prompt = str(namespace["messages"](row))
        assert row["target"]["prompt"] not in prompt
        assert row["target"]["explanation"] not in prompt
        for invalid in [True, -1, len(row["target"]["options"])]:
            assert not namespace["valid"]({**row["target"], "correct_index": invalid})
        assert not namespace["valid"]({**row["target"], "options": ["Да", "да "]})
