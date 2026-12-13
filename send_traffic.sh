#!/bin/bash
# Sends 100 test questions to the running Bank Bot.
# Run this in a SECOND Terminal window while start.sh is running.
cd "$(dirname "$0")"
.venv/bin/python traffic.py "${1:-100}"
