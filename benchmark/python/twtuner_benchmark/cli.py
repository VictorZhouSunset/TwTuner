import argparse
import json
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .scaffold import run_smoke


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TwTuner scaffold tools; no pitch scoring is implemented")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="report the local build environment as JSON")
    smoke = commands.add_parser("smoke", help="validate the native silence/null harness fixture")
    smoke.add_argument("--runner", type=Path, required=True)
    smoke.add_argument("--config", type=Path)
    smoke.add_argument("--output", type=Path)
    smoke.add_argument("--build-info", type=Path)
    args = parser.parse_args(argv)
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
        summary = run_smoke(root, args.runner, config, output, args.build_info)
    except (OSError, ValueError) as error:
        print(f"twtuner: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"output": str(output), **summary}, indent=2))
    return 0
