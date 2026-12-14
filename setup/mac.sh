#!/bin/sh
# Mac setup. Run from the repository folder:  sh setup/mac.sh
set -e
cd "$(dirname "$0")/.."
# use a Python between 3.9 and 3.12; newer ones have no matching packages yet
PY=""
for c in python3.11 python3.12 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(not (3, 9) <= sys.version_info[:2] <= (3, 12))' 2>/dev/null; then PY="$c"; break; fi
done
if [ ! -d .venv ]; then
  [ -n "$PY" ] || { echo "Install Python 3.11 from python.org first."; exit 1; }
  "$PY" -m venv .venv
fi
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
[ -f .env ] || { cp .env.example .env; echo "Created .env - open it and paste your GEMINI_API_KEY."; }
./.venv/bin/python scripts/dub.py get-ctas
./.venv/bin/python scripts/dub.py check
echo "Next time, use: ./.venv/bin/python scripts/dub.py <command>"
