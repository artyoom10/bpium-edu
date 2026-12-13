"""Bounded local embedding requests. Only the child loads ONNX and holds the text index."""

import json
import re
import subprocess
import sys
import threading
from collections.abc import Callable

from bpium_edu.schemas.search import Alignment, SearchResults, SourceFragment
from bpium_edu.services import e5

MAX_PASSAGES = 64
_LOCK = threading.Lock()
Scorer = Callable[[list[str], list[str]], list[list[float]]]


class ModelUnavailable(Exception):
    pass


def installed() -> bool:
    return all((e5.DIRECTORY / name).is_file() for name in e5.FILES)


def score(queries: list[str], texts: list[str]) -> list[list[float]]:
    if not installed() or len(texts) > MAX_PASSAGES or not _LOCK.acquire(blocking=False):
        raise ModelUnavailable
    try:
        job = subprocess.run(
            [sys.executable, "-m", "bpium_edu.services.semantic"],
            input=json.dumps([queries, texts]).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=8,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        matrix = json.loads(job.stdout)
        if len(matrix) != len(queries) or any(
            len(row) != len(texts) or not all(-1.01 <= v <= 1.01 for v in row) for row in matrix
        ):
            raise ModelUnavailable
        return matrix
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
        raise ModelUnavailable from exc
    finally:
        _LOCK.release()


def rank(
    query: str, chunks: list[SourceFragment], limit: int, scorer: Scorer = score
) -> SearchResults:
    if not chunks:
        return SearchResults(method="e5_int8", fragments=[])
    if len(chunks) > MAX_PASSAGES:
        raise ModelUnavailable
    weights = scorer([query], [chunk.title + "\n" + chunk.content for chunk in chunks])[0]
    best = sorted(range(len(chunks)), key=weights.__getitem__, reverse=True)
    return SearchResults(
        method="e5_int8",
        fragments=[chunks[i].model_copy(update={"rank": weights[i]}) for i in best[:limit]],
    )


def align(text: str, criteria: list[str], scorer: Scorer = score) -> Alignment:
    parts = [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n+", text) if s.strip()]
    if not 2 <= len(parts) <= 24:
        raise ValueError("Expected 2–24 sentences")
    weights = scorer(criteria, parts)
    return Alignment(quotes=[parts[max(range(len(parts)), key=row.__getitem__)] for row in weights])


if __name__ == "__main__":
    questions, passages = json.load(sys.stdin.buffer)
    model = e5.E5()
    print(json.dumps(model.score(questions, passages)))
