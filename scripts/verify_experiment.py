"""Audit a downloaded project experiment without loading weights or extracting files."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

from pydantic import ValidationError

from bpium_edu.schemas.generation import GeneratedQuestion, parse_draft


def verify(path: Path) -> dict:
    with ZipFile(path) as archive:

        def read(name):
            if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size > 1_000_000:
                raise ValueError("Missing, ambiguous or oversized experiment data")
            return json.loads(archive.read(name))

        config = read("config.json")
        data = read("data.json")
        training = read("training.json")
        metrics = read("metrics.json")
        adapter = read("adapter/adapter_config.json")
        if adapter["peft_type"] != "LORA" or adapter["base_model_name_or_path"] != config["model"]:
            raise ValueError("Unexpected adapter")
        weights = archive.getinfo("adapter/adapter_model.safetensors")
        if not 0 < weights.file_size < 100_000_000:
            raise ValueError("Unexpected weight size")
        if not all(
            math.isfinite(x) for x in [training["before"], training["after"], *training["loss"]]
        ):
            raise ValueError("Non-finite training loss")
        if not training["loss"] or not any(row["split"] == "train" for row in data):
            raise ValueError("Missing training results")
        if any(row["status"] != "APPROVED" for row in data):
            raise ValueError("Unreviewed example")
        for field in ("family", "source", "context"):
            seen = {}
            for row in data:
                if seen.setdefault(row[field], row["split"]) != row["split"]:
                    raise ValueError("Training data leak")
        test = {row["id"]: row for row in data if row["split"] == "test"}
        if not test:
            raise ValueError("No test cases")
        prompts = {}
        parsed_counts = {}
        for stage in ("baseline", "adapted"):
            parsed_counts[stage] = 0
            results = read(stage + ".json")
            if len(results) != len(test) or {r["id"] for r in results} != set(test):
                raise ValueError("Different evaluation sets")
            for row in results:
                key = row["id"]
                if prompts.setdefault(key, row["prompt"]) != row["prompt"]:
                    raise ValueError("Different prompts")
                if row["source"] != test[key]["source"] or row["status"] != "DRAFT":
                    raise ValueError("Unexpected source or moderation status")
                try:
                    task = GeneratedQuestion.model_validate_json(row["raw"])
                except ValidationError:
                    task = None
                try:
                    parse_draft(row["raw"])
                except ValueError:
                    pass
                else:
                    parsed_counts[stage] += 1
                if row["valid_schema"] is not (task is not None) or row["three_options"] is not (
                    task is not None and len(task.options) == 3
                ):
                    raise ValueError("Schema score mismatch")
            for metric in ("valid_schema", "three_options", "seconds"):
                computed = sum(r[metric] for r in results) / len(results)
                if not math.isclose(computed, metrics[stage][metric]):
                    raise ValueError("Inconsistent metric")
        return dict(
            model=config["model"],
            revision=config["revision"],
            gpu=config["gpu"],
            test_count=len(test),
            parseable_including_fences=parsed_counts,
            metrics=metrics,
            training=training,
            adapter_sha256=hashlib.sha256(archive.read(weights)).hexdigest(),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    print(json.dumps(verify(parser.parse_args().archive), indent=2))
