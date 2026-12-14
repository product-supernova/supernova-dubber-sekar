#!/bin/sh
# Mac setup. Run from the repository folder:  sh setup/mac.sh
set -e
cd "$(dirname "$0")/.."
command -v python3 >/dev/null || { echo "Install Python 3.11 from python.org first."; exit 1; }
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
[ -f .env ] || { cp .env.example .env; echo "Created .env - open it and paste your GEMINI_API_KEY."; }
./.venv/bin/python scripts/dub.py get-ctas
./.venv/bin/python scripts/dub.py check
echo "Next time, use: ./.venv/bin/python scripts/dub.py <command>"
