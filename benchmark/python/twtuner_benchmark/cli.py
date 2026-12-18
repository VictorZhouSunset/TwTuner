import argparse
import json
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .history import HistoryConfig
from .scaffold import run_smoke


def parse_args(argv: list[str] | None, *, default_runner: Path | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TwTuner scaffold tools; no pitch scoring is implemented")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="report the local build environment as JSON")
    smoke = commands.add_parser("smoke", help="validate the native silence/null harness fixture")
    smoke.add_argument("--runner", type=Path, required=default_runner is None)
    smoke.add_argument("--config", type=Path)
    smoke.add_argument("--output", type=Path)
    smoke.add_argument("--build-info", type=Path)
    smoke.add_argument("--timeout", type=int, help="time limit in seconds for each runner invocation")
    smoke.add_argument("--history-seconds", type=float, default=HistoryConfig.seconds,
                       help="evaluation history in audio seconds (default: %(default)s, 0 disables)")
    smoke.add_argument("--history-max-records", type=int, default=HistoryConfig.max_records,
                       help="maximum observations in memory (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.command == "smoke":
        if args.timeout is not None and args.timeout <= 0:
            smoke.error("--timeout must be positive")
        try:
            args.history = HistoryConfig(args.history_seconds, args.history_max_records)
        except ValueError as error:
            smoke.error(str(error))
        if args.runner is None:
            args.runner = default_runner
            info = Path(f"{default_runner}.build-info.json")
            if args.build_info is None and info.is_file():
                args.build_info = info
    return args


def run(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    if args.command == "doctor":
        tools = {name: shutil.which(name) for name in ("git", "cmake", "ctest")}
        compilers = {name: shutil.which(name) for name in ("c++", "g++", "clang++", "cl")}
        # Visual Studio's default CMake generator can discover MSVC outside PATH.
        ready = sys.version_info >= (3, 11) and all(tools.values())
        print(json.dumps({"python": platform.python_version(), "executable": sys.executable,
                          "platform": platform.platform(), "tools": tools, "compiler_candidates": compilers,
                          "ready_for_configure": ready,
                          "note": "CMake configure verifies the actual C++20 compiler."}, indent=2))
        return 0 if ready else 1
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    output = args.output or root / "artifacts/runs" / run_id
    config = args.config or root / "configs/scaffold-smoke.json"
    try:
        summary = run_smoke(root, args.runner, config, output, args.build_info,
                            timeout=args.timeout, history=args.history)
    except (OSError, ValueError) as error:
        print(f"twtuner: {error} (output: {output})", file=sys.stderr)
        return 1
    print(json.dumps({"output": str(output), **summary}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    return run(parse_args(argv))
