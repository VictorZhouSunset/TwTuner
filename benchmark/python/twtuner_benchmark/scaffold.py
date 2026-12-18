"""Versioned checks of a harness fixture, independent of pitch accuracy scoring."""

import hashlib
import json
import platform
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .history import HistoryConfig, Observation, ObservationHistory

SCHEMA_VERSION = "scaffold-v1"
INTEGER_FIELDS = ("sample_rate", "sample_count", "block_size")
ObservationHandler = Callable[[Observation, ObservationHistory], None]


def load_config(path: Path) -> dict:
    return _parse_config(path.read_bytes())


def _parse_config(raw: bytes) -> dict:
    config = json.loads(raw.decode("utf-8"))
    required = {"schema_version", "algorithm_id", "dataset_id", "sample_rate", "sample_count", "block_size", "seed"}
    if not isinstance(config, dict) or set(config) != required:
        raise ValueError("scaffold config must contain exactly the documented scaffold-v1 fields")
    if (config["schema_version"] != SCHEMA_VERSION or config["algorithm_id"] != "null-fixture"
            or config["dataset_id"] != "scaffold-silence-v1"):
        raise ValueError("unsupported scaffold schema, fixture, or dataset")
    for field in INTEGER_FIELDS:
        if type(config[field]) is not int or not 1 <= config[field] <= 1_000_000:
            raise ValueError(f"{field} must be an integer in [1, 1000000]")
    if type(config["seed"]) is not int or config["seed"] != 0:
        raise ValueError("the deterministic silence fixture requires seed=0")
    return config


def validate_output(records: Iterable[dict], config: dict, *, history: HistoryConfig = HistoryConfig(),
                    on_observation: ObservationHandler | None = None) -> dict:
    """Call the evaluator with each validated observation and its live window, including it."""
    stream = iter(records)
    header = next(stream, None)
    if not isinstance(header, dict):
        raise ValueError("runner omitted its run header")
    expected_header = {key: config[key] for key in (
        "schema_version", "algorithm_id", "dataset_id", "sample_rate", "sample_count", "block_size"
    )}
    if (header != {"type": "run", **expected_header}
            or any(type(header[field]) is not int for field in INTEGER_FIELDS)):
        raise ValueError("runner header does not match the requested run")
    count, block = config["sample_count"], config["block_size"]
    window = ObservationHistory(config["sample_rate"], history)
    expected = (count + block - 1) // block
    observed = 0
    for observed, record in enumerate(stream, start=1):
        if observed > expected:
            raise ValueError("missing or extra fixture observations")
        boundary = min(observed * block, count)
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
        observation = Observation(boundary, record["audio_sample"], record["frequency_hz"],
                                  record["confidence"], record["processing_ns"])
        window.append(observation)
        if on_observation is not None:
            on_observation(observation, window)
    if observed != expected:
        raise ValueError("missing or extra fixture observations")
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "harness-smoke-only",
        "observations": observed,
        "released_samples": count,
        "history": {"window_samples": window.window_samples, "peak_records": window.peak_records,
                    "dropped_by_cap": window.dropped_by_cap},
        "accuracy_metrics": None,
        "latency_metrics": None,
    }


def validate_jsonl(path: Path, config: dict, *, history: HistoryConfig = HistoryConfig(),
                   on_observation: ObservationHandler | None = None) -> dict:
    """Validate the archived trace in one pass with bounded observation history."""
    with path.open(encoding="utf-8") as lines:
        return validate_output(map(json.loads, lines), config, history=history, on_observation=on_observation)


def git_state(root: Path) -> dict:
    def git(*arguments: str) -> str | None:
        result = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    status = git("status", "--porcelain")
    return {"revision": git("rev-parse", "HEAD"), "dirty": None if status is None else bool(status)}


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _invoke(command: list[str], stdout: Path, stderr: Path, timeout: int | None) -> None:
    # Preserve partial and non-UTF-8 output even if the process fails or times out.
    with stdout.open("wb") as out, stderr.open("wb") as err:
        subprocess.run(command, stdout=out, stderr=err, timeout=timeout, check=True)


def _read_build_info(path: Path, runner_digest: str) -> dict:
    metadata = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("build info must be a JSON object")
    if "runner_sha256" in metadata and metadata["runner_sha256"] != runner_digest:
        raise ValueError("build info SHA-256 does not match the selected runner")
    return metadata


def run_smoke(root: Path, runner: Path, config_path: Path, output: Path,
              build_info: Path | None = None, *, timeout: int | None = None,
              history: HistoryConfig = HistoryConfig()) -> dict:
    # Reserve the directory before probing the runner. Never write into a prior run.
    output.mkdir(parents=True, exist_ok=False)
    snapshot = output / "config.json"
    runner = runner.resolve()
    reproduce = [sys.executable, str(root.resolve() / "tools/dev.py"), "smoke", "--runner", str(runner),
                 "--config", str(snapshot.resolve()), "--history-seconds", str(history.seconds),
                 "--history-max-records", str(history.max_records)]
    if timeout is not None:
        reproduce += ["--timeout", str(timeout)]
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "harness-fixture-validation",
        "runner": {"path": str(runner), "version": None, "sha256": None},
        "environment": {"python": sys.version, "platform": platform.platform()},
        "build": None,
        "build_binding": "unknown",
        "timeout_seconds": timeout,
        "history": asdict(history),
        "reproduce": reproduce,
    }
    stage = "provenance"
    try:
        # Capture the checkout before an output path inside it can make it dirty.
        manifest["code"] = git_state(root)
        stage = "config"
        raw = config_path.read_bytes()
        snapshot.write_bytes(raw)
        manifest["config_sha256"] = hashlib.sha256(raw).hexdigest()
        config = _parse_config(raw)
        manifest["config"] = config
        command = [str(runner), "--smoke", "--sample-rate", str(config["sample_rate"]),
                   "--sample-count", str(config["sample_count"]), "--block-size", str(config["block_size"])]
        manifest["native_command"] = command

        stage = "runner"
        digest = hashlib.sha256(runner.read_bytes()).hexdigest()
        manifest["runner"]["sha256"] = digest
        if build_info is not None:
            stage = "build-info"
            archived_info = output / "build-info.json"
            archived_info.write_bytes(build_info.read_bytes())
            reproduce += ["--build-info", str(archived_info.resolve())]
            metadata = _read_build_info(archived_info, digest)
            manifest["build"] = metadata
            manifest["build_binding"] = "sha256" if "runner_sha256" in metadata else "unverified"

        stage = "version"
        version_out = output / "version.stdout.log"
        _invoke([str(runner), "--version"], version_out, output / "version.stderr.log", timeout)
        manifest["runner"]["version"] = version_out.read_text(encoding="utf-8").strip()
        write_json(output / "manifest.json", manifest)

        stage = "smoke"
        observations = output / "observations.jsonl"
        _invoke(command, observations, output / "runner.stderr.log", timeout)
        stage = "validate"
        summary = validate_jsonl(observations, config, history=history)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as error:
        write_json(output / "manifest.json", manifest)
        write_json(output / "summary.json", {
            "schema_version": SCHEMA_VERSION, "status": "failed", "stage": stage, "error": str(error),
            "exit_code": error.returncode if isinstance(error, subprocess.CalledProcessError) else None,
            "timed_out": isinstance(error, subprocess.TimeoutExpired),
        })
        if isinstance(error, subprocess.SubprocessError):
            raise ValueError(f"{stage}: {error}") from error
        raise
    write_json(output / "summary.json", summary)
    return summary
