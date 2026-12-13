"""Shared low-memory ONNX runtime for verified, local artifacts only."""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def verified(path: Path, expected: tuple[int, str]) -> bool:
    size, digest = expected
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


class Encoder:
    def __init__(self, directory: Path, files: dict[str, tuple[int, str]]) -> None:
        if not all(verified(directory / name, spec) for name, spec in files.items()):
            raise ValueError("Missing or damaged model files")
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.encoder = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.encoder.no_truncation()
        self.encoder.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(
            str(directory / "onnx/model_int8.onnx"), options, providers=["CPUExecutionProvider"]
        )
