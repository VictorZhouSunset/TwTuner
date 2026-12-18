"""Bounded history of validated estimates, indexed by released audio time."""

import math
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class HistoryConfig:
    seconds: float = 5.0
    max_records: int = 2048

    def __post_init__(self) -> None:
        if type(self.seconds) not in (int, float) or not math.isfinite(self.seconds) or self.seconds < 0:
            raise ValueError("--history-seconds must be finite and nonnegative")
        if type(self.max_records) is not int or self.max_records <= 0:
            raise ValueError("--history-max-records must be a positive integer")


@dataclass(frozen=True, slots=True)
class Observation:
    available_sample: int
    audio_sample: int
    frequency_hz: float | None
    confidence: float
    processing_ns: int


class ObservationHistory:
    """Live, oldest-first window for a single run. The caller validates ordering."""

    def __init__(self, sample_rate: int, config: HistoryConfig):
        # Round once, without a binary float crossing an exact sample boundary.
        self.window_samples = math.ceil(Fraction(str(config.seconds)) * sample_rate)
        self._limit = config.max_records
        self._records: deque[Observation] = deque()
        self.peak_records = 0
        self.dropped_by_cap = 0

    def __iter__(self) -> Iterator[Observation]:
        return iter(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def append(self, observation: Observation) -> None:
        if not self.window_samples:
            return
        cutoff = observation.available_sample - self.window_samples
        while self._records and self._records[0].available_sample <= cutoff:
            self._records.popleft()
        if len(self._records) == self._limit:
            self._records.popleft()
            self.dropped_by_cap += 1
        self._records.append(observation)
        self.peak_records = max(self.peak_records, len(self._records))
