"""Compare predictions with preassigned synthetic labels. No labelled text goes to a service."""

import json
from collections import Counter
from pathlib import Path
from time import perf_counter

from bpium_edu.schemas.nli import CheckText
from bpium_edu.services.nli import ROOT, MiniLM, load_rubrics


def datasets():
    rubrics = load_rubrics()
    pilot = [
        (CheckText(code=r.code, text=e.text), e.expected)
        for r in rubrics.values()
        for e in r.examples
    ]
    records = json.loads((ROOT / "content/reasoning-control.json").read_bytes())
    control = [(CheckText(code=r["code"], text=r["text"]), r["expected"]) for r in records]
    return {"pilot": pilot, "control": control}


def run(output: Path | None = None):
    started = perf_counter()
    model = MiniLM()
    print(f"Load: {perf_counter() - started:.2f} s")
    reports = []
    for name, rows in datasets().items():
        started = perf_counter()
        counts = Counter()
        for item, expected in rows:
            result = model.predict(item)
            reports.append(result.model_dump())
            for p, label in zip(result.predictions, expected, strict=True):
                if p.label == "review":
                    counts["review"] += 1
                elif p.label == "support":
                    counts["TP" if label == "1" else "FP"] += 1
                else:
                    counts["TN" if label == "0" else "FN"] += 1
        print(name, dict(counts), f"{perf_counter() - started:.2f} s")
    if output:
        output.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    run(parser.parse_args().out)
