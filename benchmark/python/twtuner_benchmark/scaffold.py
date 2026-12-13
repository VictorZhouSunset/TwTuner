"""Versioned checks of a harness fixture, independent of pitch accuracy scoring."""

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "scaffold-v1"


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    required = {"schema_version", "algorithm_id", "dataset_id", "sample_rate", "sample_count", "block_size", "seed"}
    if not isinstance(config, dict) or set(config) != required:
        raise ValueError("scaffold config must contain exactly the documented scaffold-v1 fields")
    if (config["schema_version"] != SCHEMA_VERSION or config["algorithm_id"] != "null-fixture"
            or config["dataset_id"] != "scaffold-silence-v1"):
        raise ValueError("unsupported scaffold schema, fixture, or dataset")
    for field in ("sample_rate", "sample_count", "block_size"):
        if type(config[field]) is not int or not 1 <= config[field] <= 1_000_000:
            raise ValueError(f"{field} must be an integer in [1, 1000000]")
    if type(config["seed"]) is not int or config["seed"] != 0:
        raise ValueError("the deterministic silence fixture requires seed=0")
    return config


def validate_output(records: list[dict], config: dict) -> dict:
    if not records or not isinstance(records[0], dict):
        raise ValueError("runner omitted its run header")
    expected_header = {key: config[key] for key in (
        "schema_version", "algorithm_id", "dataset_id", "sample_rate", "sample_count", "block_size"
    )}
    if records[0] != {"type": "run", **expected_header}:
        raise ValueError("runner header does not match the requested run")
    count, block = config["sample_count"], config["block_size"]
    boundaries = [min(first + block, count) for first in range(0, count, block)]
    if len(records) - 1 != len(boundaries):
        raise ValueError("missing or extra fixture observations")
    for record, boundary in zip(records[1:], boundaries):
        if not isinstance(record, dict) or set(record) != {
            "type", "available_sample", "audio_sample", "frequency_hz", "confidence", "processing_ns"
        }:
            raise ValueError("unexpected observation fields")
        if (record["type"] != "estimate" or type(record["available_sample"]) is not int
                or record["available_sample"] != boundary):
            raise ValueError("output availability does not match the released audio boundary")
        if type(record["audio_sample"]) is not int or record["audio_sample"] != boundary - 1:
            raise ValueError("fixture audio position is outside its expected released block")
        if record["frequency_hz"] is not None or type(record["confidence"]) not in (int, float) or record["confidence"] != 0:
            raise ValueError("the null fixture must report no pitch with zero confidence")
        if type(record["processing_ns"]) is not int or record["processing_ns"] < 0:
            raise ValueError("invalid execution duration")
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "harness-smoke-only",
        "observations": len(boundaries),
        "released_samples": count,
        "accuracy_metrics": None,
        "latency_metrics": None,
    }


def git_state(root: Path) -> dict:
    def git(*arguments: str) -> str | None:
        result = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    status = git("status", "--porcelain")
    return {"revision": git("rev-parse", "HEAD"), "dirty": None if status is None else bool(status)}


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_smoke(root: Path, runner: Path, config_path: Path, output: Path, build_info: Path | None = None) -> dict:
    config = load_config(config_path)
    runner = runner.resolve(strict=True)
    command = [str(runner), "--smoke", "--sample-rate", str(config["sample_rate"]),
               "--sample-count", str(config["sample_count"]), "--block-size", str(config["block_size"])]
    version = subprocess.run([str(runner), "--version"], capture_output=True, text=True, check=True).stdout.strip()
    # A run directory is immutable evidence: callers must choose a new destination.
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "harness-fixture-validation",
        "code": git_state(root),
        "config": config,
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "runner": {"version": version, "sha256": hashlib.sha256(runner.read_bytes()).hexdigest()},
        "environment": {"python": sys.version, "platform": platform.platform()},
        "build": json.loads(build_info.read_text(encoding="utf-8")) if build_info else None,
        "native_command": command,
        "reproduce": [sys.executable, str(root / "tools/dev.py"), "smoke", "--runner", str(runner),
                      "--config", str(config_path.resolve())],
    }
    write_json(output / "manifest.json", manifest)
    write_json(output / "config.json", config)
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    (output / "observations.jsonl").write_text(result.stdout, encoding="utf-8")
    (output / "runner.stderr.log").write_text(result.stderr, encoding="utf-8")
    try:
        if result.returncode != 0:
            raise ValueError(f"native runner exited with code {result.returncode}; inspect runner.stderr.log")
        records = [json.loads(line) for line in result.stdout.splitlines()]
        summary = validate_output(records, config)
    except (ValueError, TypeError) as error:
        write_json(output / "summary.json", {"schema_version": SCHEMA_VERSION, "status": "failed", "error": str(error)})
        raise
    write_json(output / "summary.json", summary)
    return summary
