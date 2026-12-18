import unittest

from twtuner_benchmark.history import HistoryConfig, Observation, ObservationHistory
from twtuner_benchmark.scaffold import validate_output


class HistoryTests(unittest.TestCase):
    def evaluate(self, rate, count, block, history=HistoryConfig()):
        config = dict(schema_version="scaffold-v1", algorithm_id="null-fixture",
                      dataset_id="scaffold-silence-v1", sample_rate=rate, sample_count=count, block_size=block)

        def records():
            yield {"type": "run", **config}
            for start in range(0, count, block):
                end = min(start + block, count)
                yield dict(type="estimate", available_sample=end, audio_sample=end - 1,
                           frequency_hz=None, confidence=0, processing_ns=123)

        snapshots = []

        def collect(current, window):
            snapshots.append((current.available_sample, [item.available_sample for item in window]))

        summary = validate_output(records(), config, history=history, on_observation=collect)
        return snapshots, summary["history"]

    def test_default_retains_five_audio_seconds_including_current_record(self):
        snapshots, stats = self.evaluate(rate=2, count=12, block=2)
        self.assertEqual(snapshots[0], (2, [2]))
        self.assertEqual(snapshots[-1], (12, [4, 6, 8, 10, 12]))
        self.assertEqual(stats, dict(window_samples=10, peak_records=5, dropped_by_cap=0))

    def test_fractional_duration_and_short_tail_use_actual_boundaries(self):
        snapshots, stats = self.evaluate(10, 10, 3, HistoryConfig(seconds=0.35))
        self.assertEqual(stats["window_samples"], 4)
        self.assertEqual(snapshots[-2:], [(9, [6, 9]), (10, [9, 10])])

    def test_exact_decimal_boundary_and_gap_use_availability_only(self):
        window = ObservationHistory(100, HistoryConfig(seconds=0.07, max_records=1))
        for boundary in (1, 8, 100):
            item = Observation(boundary, 0, None, 0, 9999999)
            window.append(item)
            self.assertEqual(list(window), [item])
        self.assertEqual(window.dropped_by_cap, 0)

    def test_cap_only_counts_early_evictions(self):
        snapshots, stats = self.evaluate(10, 8, 2, HistoryConfig(max_records=2))
        self.assertEqual(snapshots[-1], (8, [6, 8]))
        self.assertEqual(stats, dict(window_samples=50, peak_records=2, dropped_by_cap=2))

    def test_disabled_history_still_delivers_every_observation(self):
        snapshots, stats = self.evaluate(10, 5, 2, HistoryConfig(seconds=0))
        self.assertEqual(snapshots, [(2, []), (4, []), (5, [])])
        self.assertEqual(stats, dict(window_samples=0, peak_records=0, dropped_by_cap=0))

    def test_invalid_limits_are_rejected(self):
        for seconds in (-1, float("nan"), float("inf"), True):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                HistoryConfig(seconds=seconds)
        for limit in (0, -1, 1.5, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                HistoryConfig(max_records=limit)
