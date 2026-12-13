"""Multilingual semantic retrieval, not correctness or confidence scoring."""

from bpium_edu.services.onnx import ROOT, Encoder

MODEL = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
DIRECTORY = ROOT / ".local" / "e5" / REVISION
FILES = {
    "tokenizer.json": (
        17082730,
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    ),
    "onnx/model_int8.onnx": (
        118054593,
        "4d24e2bc01a447951524466ef533e52944bf48509e6552810bcee1a2711cb02c",
    ),
}


class E5(Encoder):
    def __init__(self):
        super().__init__(DIRECTORY, FILES)

    def embed(self, text: str, *, query: bool):
        import numpy as np

        encoded = self.encoder.encode(("query: " if query else "passage: ") + text)
        if len(encoded.ids) > 512:
            raise OverflowError("Input exceeds the model limit")
        tokens = np.array([encoded.ids], dtype=np.int64)
        values = {
            "input_ids": tokens,
            "attention_mask": np.ones_like(tokens),
            "token_type_ids": np.zeros_like(tokens),
        }
        inputs = {i.name: values[i.name] for i in self.session.get_inputs()}
        # No padding, so every token belongs in the mean.
        vector = self.session.run(None, inputs)[0][0].mean(axis=0)
        norm = np.linalg.norm(vector)
        if vector.shape != (384,) or not np.isfinite(norm) or not norm:
            raise ValueError("Unexpected embedding")
        return vector / norm

    def score(self, queries: list[str], texts: list[str]) -> list[list[float]]:
        import numpy as np

        index = np.stack([self.embed(text, query=False) for text in texts])
        return [(index @ self.embed(q, query=True)).tolist() for q in queries]
