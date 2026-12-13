#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
"${PYTHON:-python3}" -m pip install -r requirements-dev.txt
"${PYTHON:-python3}" tools/dev.py doctor
