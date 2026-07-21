#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
python -c "import flask, flask_sock" >/dev/null 2>&1 || python -m pip install -r requirements.txt
python -m tools.gui_debugger
