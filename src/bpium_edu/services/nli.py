"""Small, offline, three-way NLI over public criteria and user-provided text."""

from pydantic import TypeAdapter

from bpium_edu.domain.reasoning import Rubric
from bpium_edu.schemas.nli import CheckText, Prediction, TextReport
from bpium_edu.services.onnx import ROOT, Encoder

MODEL = "onnx-community/multilingual-MiniLMv2-L6-mnli-xnli-ONNX"
REVISION = "ca5daf3d11b6c4b3143b1f4602a2edfb64c3ad7e"
DIRECTORY = ROOT / ".local" / "minilm" / REVISION
FILES = {
    "tokenizer.json": (
        17082832,
        "d0091a328b3441d754e481db5a390d7f3b8dabc6016869fd13ba350d23ddc4cd",
    ),
    "onnx/model_int8.onnx": (
        107415176,
        "55614f3c7da74184742eaa0006b978744437aa91de9ba4913db42f94d7844a8f",
    ),
}


def load_rubrics() -> dict[str, Rubric]:
    data = (ROOT / "content" / "reasoning.json").read_bytes()
    return {r.code: r for r in TypeAdapter(list[Rubric]).validate_json(data)}


class MiniLM(Encoder):
    def __init__(self) -> None:
        super().__init__(DIRECTORY, FILES)
        self.rubrics = load_rubrics()

    def predict(self, item: CheckText) -> TextReport:
        import numpy as np

        rubric = self.rubrics[item.code]
        results = []
        for criterion in rubric.criteria:
            pair = self.encoder.encode(item.text, criterion)
            if len(pair.ids) > 512:
                raise OverflowError("Input exceeds the model limit")
            inputs = {
                "input_ids": np.asarray([pair.ids], dtype=np.int64),
                "attention_mask": np.asarray([pair.attention_mask], dtype=np.int64),
            }
            logits = self.session.run(["logits"], inputs)[0][0]
            weights = np.exp(logits - logits.max())
            scores = [round(1000 * p) for p in (weights / weights.sum()).tolist()]
            results.append(Prediction(support=scores[0], neutral=scores[1], conflict=scores[2]))
        return TextReport(revision=REVISION, digest=rubric.digest(item.text), predictions=results)
