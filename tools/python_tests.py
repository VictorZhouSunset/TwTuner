"""Run the Python tests without requiring an editable install or third-party packages."""

import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "benchmark/python"))
suite = unittest.defaultTestLoader.discover(str(root / "tests/python"))
raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
