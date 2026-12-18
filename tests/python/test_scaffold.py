import copy
import json
import os
import subprocess
import tempfile
import tracemalloc
import unittest
from pathlib import Path

from twtuner_benchmark.scaffold import load_config, run_smoke, validate_jsonl, validate_output

ROOT = Path(__file__).resolve().parents[2]


class OutputContractTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(ROOT / "configs/scaffold-smoke.json")
        self.config.update(sample_count=5, block_size=3)
        self.records = [{"type": "run", **{k: v for k, v in self.config.items() if k != "seed"}}]
        self.records += [{"type": "estimate", "available_sample": end, "audio_sample": end - 1,
                          "frequency_hz": None, "confidence": 0, "processing_ns": 0} for end in (3, 5)]

    def test_short_final_block_is_preserved(self):
        summary = validate_output(self.records, self.config)
        self.assertEqual(summary["released_samples"], 5)
        self.assertEqual(summary["observations"], 2)
        self.assertIsNone(summary["accuracy_metrics"])
        self.assertIsNone(summary["latency_metrics"])

    def test_future_audio_position_is_rejected(self):
        self.records[1]["audio_sample"] = 4
        with self.assertRaisesRegex(ValueError, "released block"):
            validate_output(self.records, self.config)

    def test_run_header_requires_integer_echoes(self):
        for field in ("sample_count", "sample_rate", "block_size"):
            for value in (True, 1.0, 2):
                with self.subTest(field=field, value=value):
                    config = dict(self.config, sample_rate=1, sample_count=1, block_size=1)
                    header = {"type": "run", **{k: v for k, v in config.items() if k != "seed"}, field: value}
                    observation = dict(self.records[1], available_sample=1, audio_sample=0)
                    with self.assertRaisesRegex(ValueError, "header"):
                        validate_output([header, observation], config)

    def test_backdated_availability_is_rejected(self):
        self.records[1]["available_sample"] = 1
        with self.assertRaisesRegex(ValueError, "availability"):
            validate_output(self.records, self.config)

    def test_missing_observations_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            validate_output(self.records[:-1], self.config)

    def test_single_pass_input_requires_header_and_exact_record_count(self):
        with self.assertRaisesRegex(ValueError, "header"):
            validate_output(iter(()), self.config)
        for rows in (self.records[:1], self.records + [self.records[-1]]):
            with self.subTest(length=len(rows)), self.assertRaisesRegex(ValueError, "missing or extra"):
                validate_output(iter(rows), self.config)

    def test_jsonl_validation_checks_the_tail(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "observations.jsonl"
            trace = "\r\n".join(map(json.dumps, self.records))
            path.write_bytes(trace.encode())
            self.assertEqual(validate_jsonl(path, self.config)["observations"], 2)
            path.write_bytes((trace + "\r\n{").encode())
            with self.assertRaises(json.JSONDecodeError):
                validate_jsonl(path, self.config)

    def test_large_trace_has_bounded_validation_memory(self):
        count = 32_768
        config = dict(self.config, sample_count=count, block_size=1)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "observations.jsonl"
            with path.open("w", encoding="utf-8") as out:
                print(json.dumps(dict(self.records[0], sample_count=count, block_size=1)), file=out)
                for i in range(count):
                    print(json.dumps(dict(self.records[1], available_sample=i + 1, audio_sample=i)), file=out)

            # Measure just validation. Even a list of all expected boundaries exceeds 512 KiB.
            tracing = tracemalloc.is_tracing()
            if not tracing:
                tracemalloc.start()
            try:
                tracemalloc.reset_peak()
                initial, _ = tracemalloc.get_traced_memory()
                summary = validate_jsonl(path, config)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                if not tracing:
                    tracemalloc.stop()
            self.assertEqual(summary["observations"], count)
            self.assertLess(peak - initial, 512 * 1024)

    def test_negative_execution_duration_is_rejected(self):
        self.records[1]["processing_ns"] = -1
        with self.assertRaisesRegex(ValueError, "execution duration"):
            validate_output(self.records, self.config)

    def test_unknown_config_and_boolean_sizes_are_rejected(self):
        config = copy.deepcopy(self.config)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "config.json"
            for invalid in ({**config, "block_size": True}, {**config, "allow_future_audio": True}):
                path.write_text(json.dumps(invalid), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_config(path)


@unittest.skipUnless(os.environ.get("TWTUNER_RUNNER"), "native integration runs through tools/dev.py check")
class NativeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.runner = Path(os.environ["TWTUNER_RUNNER"])

    def test_real_runner_exports_traceable_evidence_and_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "run"
            summary = run_smoke(ROOT, self.runner, ROOT / "configs/scaffold-smoke.json", output)
            self.assertEqual(summary["status"], "harness-smoke-only")
            self.assertEqual(summary["observations"], 8)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["runner"]["sha256"]), 64)
            self.assertEqual(len(manifest["config_sha256"]), 64)
            self.assertIn("dirty", manifest["code"])
            self.assertIn("reproduce", manifest)
            before = (output / "observations.jsonl").read_bytes()
            with self.assertRaises(FileExistsError):
                run_smoke(ROOT, self.runner, ROOT / "configs/scaffold-smoke.json", output)
            self.assertEqual((output / "observations.jsonl").read_bytes(), before)

    def test_fixture_is_explicitly_not_a_pitch_algorithm(self):
        result = subprocess.run([str(self.runner), "--list-algorithms"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), [{"id": "null-fixture", "kind": "harness-fixture"}])

    def test_runner_rejects_invalid_inputs(self):
        for arguments in (("--block-size", "0"), ("--sample-count", "-1"), ("--unknown", "1")):
            result = subprocess.run([str(self.runner), "--smoke", *arguments], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")

    def test_runner_rejects_failed_stdout(self):
        for mode in ("--version", "--list-algorithms", "--smoke"):
            with self.subTest(mode=mode):
                if Path("/dev/full").is_char_device():
                    # Exercise the stream error handler without relying on SIGPIPE.
                    sink = open("/dev/full", "wb")
                else:
                    read_fd, write_fd = os.pipe()
                    os.close(read_fd)
                    sink = os.fdopen(write_fd, "wb")
                with sink:
                    result = subprocess.run([self.runner, mode], stdout=sink, stderr=subprocess.PIPE)
                self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
