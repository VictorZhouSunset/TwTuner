import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from twtuner_benchmark.scaffold import run_smoke

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/scaffold-smoke.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.output = self.directory / "evidence"

    def run_probe(self, version="print('test')", smoke="pass", **options):
        # Use real child processes for byte streams and exit codes, including on Windows.
        python = Path(sys.executable).resolve()
        run = subprocess.run

        def invoke(command, **kwargs):
            if command[0] == str(python):
                script = version if command[1] == "--version" else smoke
                command = [sys.executable, "-c", "import sys\n" + script]
            return run(command, **kwargs)

        with patch("subprocess.run", side_effect=invoke):
            with self.assertRaises((ValueError, OSError, subprocess.SubprocessError)):
                run_smoke(ROOT, python, CONFIG, self.output, **options)
        summary = read_json(self.output / "summary.json")
        self.assertEqual(summary["status"], "failed")
        return summary

    def test_failed_version_preserves_diagnostics_without_running_smoke(self):
        summary = self.run_probe(version="print('probe failed', file=sys.stderr); sys.exit(23)")
        self.assertEqual((summary["stage"], summary["exit_code"]), ("version", 23))
        self.assertIn(b"probe failed", (self.output / "version.stderr.log").read_bytes())
        self.assertFalse((self.output / "observations.jsonl").exists())
        self.assertIsNone(read_json(self.output / "manifest.json")["runner"]["version"])

    def test_bad_encoding_keeps_both_raw_streams(self):
        summary = self.run_probe(smoke="sys.stdout.buffer.write(b'\\xff\\r\\n'); sys.stderr.buffer.write(b'\\xfe')")
        self.assertEqual(summary["stage"], "validate")
        self.assertEqual((self.output / "observations.jsonl").read_bytes(), b"\xff\r\n")
        self.assertEqual((self.output / "runner.stderr.log").read_bytes(), b"\xfe")

    def test_nonzero_exit_preserves_partial_output(self):
        summary = self.run_probe(smoke="print('partial'); sys.exit(17)")
        self.assertEqual((summary["stage"], summary["exit_code"]), ("smoke", 17))
        self.assertEqual((self.output / "observations.jsonl").read_bytes().strip(), b"partial")

    def test_timeout_preserves_flushed_output(self):
        summary = self.run_probe(smoke="import time; print('started', flush=True); time.sleep(30)", timeout=2)
        self.assertEqual(summary["stage"], "smoke")
        self.assertTrue(summary["timed_out"])
        self.assertEqual((self.output / "observations.jsonl").read_bytes().strip(), b"started")

    def test_missing_executable_leaves_failure_summary(self):
        with self.assertRaises(OSError):
            run_smoke(ROOT, self.directory / "missing", CONFIG, self.output)
        self.assertEqual(read_json(self.output / "summary.json")["status"], "failed")


@unittest.skipUnless(os.environ.get("TWTUNER_RUNNER"), "requires a built runner")
class ReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.runner = Path(os.environ["TWTUNER_RUNNER"])
        self.command = [sys.executable, str(ROOT / "tools/dev.py"), "smoke"]

    def test_window_limits_replay_without_truncating_evidence(self):
        output = self.directory / "original"
        subprocess.run([*self.command, "--runner", self.runner, "--output", output,
                        "--history-seconds", "0.5", "--history-max-records", "2"],
                       capture_output=True, check=True)
        manifest = read_json(output / "manifest.json")
        self.assertEqual(manifest["history"], {"seconds": 0.5, "max_records": 2})
        self.assertEqual((output / "config.json").read_bytes(), CONFIG.read_bytes())
        summary = read_json(output / "summary.json")
        self.assertEqual(summary["history"], dict(window_samples=24000, peak_records=2, dropped_by_cap=6))
        self.assertEqual(summary["observations"], 8)
        self.assertEqual(len((output / "observations.jsonl").read_bytes().splitlines()), 9)
        replay = self.directory / "replay"
        subprocess.run([*manifest["reproduce"], "--output", replay], capture_output=True, check=True)
        self.assertEqual(read_json(replay / "manifest.json")["history"], manifest["history"])
        self.assertEqual(read_json(replay / "summary.json"), summary)

    def test_custom_runner_has_no_implicit_build_and_replays_archived_bytes(self):
        runner = self.directory / self.runner.name
        shutil.copy2(self.runner, runner)
        source = self.directory / "custom.json"
        raw = json.dumps(dict(read_json(CONFIG), sample_count=7)).encode() + b"\r\n"
        source.write_bytes(raw)
        output = self.directory / "original"
        subprocess.run([*self.command, "--runner", runner, "--config", source, "--output", output],
                       capture_output=True, check=True)
        manifest = read_json(output / "manifest.json")
        self.assertIsNone(manifest["build"])
        self.assertEqual((output / "config.json").read_bytes(), raw)
        self.assertEqual(manifest["config_sha256"], hashlib.sha256(raw).hexdigest())
        source.unlink()
        replay = self.directory / "replay"
        subprocess.run([*manifest["reproduce"], "--output", replay], capture_output=True, check=True)
        self.assertEqual(read_json(replay / "summary.json"), read_json(output / "summary.json"))
        self.assertIsNone(read_json(replay / "manifest.json")["build"])

    def test_incompatible_build_record_is_rejected(self):
        info = self.directory / "build.json"
        info.write_text(json.dumps({"runner_sha256": "0" * 64}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            run_smoke(ROOT, self.runner, CONFIG, self.directory / "run", info)

    def test_explicit_build_record_is_archived_for_replay(self):
        info = self.directory / "build.json"
        digest = hashlib.sha256(self.runner.read_bytes()).hexdigest()
        metadata = {"runner_sha256": digest, "compiler_id": "test"}
        info.write_text(json.dumps(metadata), encoding="utf-8")
        output = self.directory / "run"
        subprocess.run([*self.command, f"--runner={self.runner}", f"--build-info={info}", "--output", output],
                       capture_output=True, check=True)
        manifest = read_json(output / "manifest.json")
        self.assertEqual(manifest["runner"]["sha256"], digest)
        self.assertEqual(manifest["build"], metadata)
        self.assertEqual(manifest["build_binding"], "sha256")
        info.unlink()
        replay = self.directory / "replay"
        subprocess.run([*manifest["reproduce"], "--output", replay], capture_output=True, check=True)
        self.assertEqual(read_json(replay / "manifest.json")["build"], metadata)
