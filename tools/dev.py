#!/usr/bin/env python3
"""One cross-platform entry point. Python 3.11+, CMake 3.25+, C++20 compiler."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark/python"))

from twtuner_benchmark.cli import main as benchmark_main  # noqa: E402


def execute(*command: str, env: dict | None = None) -> None:
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def runner_path() -> Path:
    name = "twtuner_runner.exe" if os.name == "nt" else "twtuner_runner"
    directory = ROOT / "build/dev/benchmark/runner"
    for candidate in (directory / "Debug" / name, directory / name):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("native runner missing; run configure and build first")


def run_tests() -> None:
    execute("ctest", "--preset", "dev")
    environment = dict(os.environ, TWTUNER_RUNNER=str(runner_path()))
    execute(sys.executable, str(ROOT / "tools/python_tests.py"), env=environment)


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "help"
    try:
        if command == "doctor":
            return benchmark_main(["--root", str(ROOT), "doctor"])
        if command in ("configure", "check"):
            execute("cmake", "--preset", "dev")
        if command in ("build", "check"):
            execute("cmake", "--build", "--preset", "dev")
        if command in ("test", "check"):
            run_tests()
        if command in ("smoke", "check"):
            arguments = ["--root", str(ROOT), "smoke"]
            if "--runner" not in sys.argv[2:]:
                arguments += ["--runner", str(runner_path())]
            build_info = ROOT / "build/dev/build-info.json"
            if build_info.exists() and "--build-info" not in sys.argv[2:]:
                arguments += ["--build-info", str(build_info)]
            arguments += sys.argv[2:]
            return benchmark_main(arguments)
        if command not in ("configure", "build", "test"):
            print("Usage: python tools/dev.py {doctor|configure|build|test|smoke|check}")
            return 0 if command == "help" else 2
        return 0
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"dev: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
