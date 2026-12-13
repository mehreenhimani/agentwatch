#!/bin/bash
# Starts the Bank Bot on http://localhost:8000  (stop it with Ctrl + C)
cd "$(dirname "$0")"
if [ ! -d .venv ]; then echo "Please run  bash setup.sh  first."; exit 1; fi
.venv/bin/python -m uvicorn main:app --port 8000
