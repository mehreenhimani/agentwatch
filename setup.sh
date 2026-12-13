#!/bin/bash
# One-time setup: creates a private Python "box" (.venv) for this project
# and installs the libraries into it. Nothing is installed system-wide.
set -e
cd "$(dirname "$0")"
echo "1/3 Creating Python environment (.venv) ..."
python3 -m venv .venv
echo "2/3 Installing libraries (about 1 minute) ..."
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
if [ ! -f .env ]; then
  cp .env.example .env
  echo "3/3 Created your private settings file .env"
else
  echo "3/3 .env already exists (kept as it is)"
fi
echo ""
echo "Setup finished. Next: put your Grafana Cloud values into .env  (open -e .env)"
