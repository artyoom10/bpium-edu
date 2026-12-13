"""Replay synthetic, non-independent regression sets, without storing learner data."""

import json
from collections import Counter

from bpium_edu.schemas.nli import CheckText
from bpium_edu.services.coach import review
from bpium_edu.services.e5 import E5, ROOT
from bpium_edu.services.nli import load_rubrics
from scripts.evaluate_nli import datasets


def challenge():
    records = json.loads((ROOT / "content/reasoning-challenge.json").read_bytes())
    return [(CheckText(code=r["code"], text=r["text"]), r["expected"]) for r in records]


def run(use_model: bool):
    scorer = E5().score if use_model else None
    rubrics = load_rubrics()
    for name, rows in {**datasets(), "challenge": challenge()}.items():
        counts = Counter()
        for item, labels in rows:
            report = review(item, rubrics[item.code], scorer)
            for step, label in zip(report.steps, labels, strict=True):
                if step.question:
                    counts["follow_up"] += 1
                if step.status in ("unclear", "conflict"):
                    counts["defer"] += 1
                elif step.status == "supported":
                    counts["correct_support" if label in "1+" else "false_support"] += 1
                else:
                    counts["correct_error" if label in "0-" else "false_error"] += 1
        print(name, dict(counts))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", action="store_true")
    run(parser.parse_args().e5)
