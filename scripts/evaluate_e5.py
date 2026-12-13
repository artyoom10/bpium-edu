"""Evaluate the two retrieval methods against the same published, seeded topics."""

import json
from uuid import UUID

from bpium_edu.repositories.postgres import PostgresRepository
from bpium_edu.services.e5 import E5, ROOT
from bpium_edu.services.semantic import MAX_PASSAGES, align, rank
from scripts.seed_content import content_id


def compare(repository: PostgresRepository, actor: UUID) -> dict:
    model = E5()
    content = ROOT / "content"
    rows = json.loads((content / "retrieval-eval.json").read_bytes())["cases"]
    ids = {content_id(r["topic"]) for r in rows if r["topic"]}
    chunks = [c for c in repository.visible_chunks(actor, MAX_PASSAGES + 1) if c.topic_id in ids]
    assert {c.topic_id for c in chunks} == ids
    results = {}
    for name, dataset in [
        ("pilot", [r for r in rows if r["topic"]]),
        ("control", json.loads((content / "retrieval-control.json").read_bytes())),
    ]:
        lexical = []
        semantic = []
        combined = []
        for row in dataset:
            query = row["query"]
            target = content_id(row["topic"])
            hits = [
                f
                for f in repository.search(actor, query, MAX_PASSAGES).fragments
                if f.topic_id in ids
            ][:3]
            lexical.append(any(f.topic_id == target for f in hits))
            best = rank(query, chunks, 3, model.score)
            semantic.append(any(f.topic_id == target for f in best.fragments))
            combined.append(lexical[-1] if hits else semantic[-1])
        results[name] = dict(
            total=len(dataset), lexical=sum(lexical), semantic=sum(semantic), combined=sum(combined)
        )
    print(results)
    return results


def check_quotes():
    from bpium_edu.services.nli import load_rubrics

    model = E5()
    data = json.loads((ROOT / "content/reasoning-control.json").read_bytes())
    rubrics = load_rubrics()
    # Sentence positions are topic references, independent of correctness labels.
    expected = [[0, 1, 2] for _ in data]
    expected[3] = [0, 0, 1]
    expected[7] = [0, None, 1]
    hits = total = 0
    for item, labels in zip(data, expected, strict=True):
        sentences = item["text"].split(". ")
        text = ". ".join(reversed([s.rstrip(".") for s in sentences])) + "."
        response = align(text, list(rubrics[item["code"]].criteria), model.score)
        for label, quote in zip(labels, response.quotes, strict=True):
            if label is not None:
                total += 1
                hits += quote.rstrip(".") == sentences[label].rstrip(".")
    print(f"Sentence retrieval: {hits}/{total}")
    return hits, total


if __name__ == "__main__":
    check_quotes()
