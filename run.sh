#!/usr/bin/env bash
# One-command local run.
set -e
cd "$(dirname "$0")/backend"
python3 seed/seed.py                      # build + seed the demo DB
echo "Starting API on http://127.0.0.1:8000  (docs at /docs)"
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
cd ../frontend
echo "Serving dashboard on http://127.0.0.1:5500/index.html"
python3 -m http.server 5500 &
FE_PID=$!
echo "Open http://127.0.0.1:5500/index.html  |  Ctrl-C to stop"
trap "kill $API_PID $FE_PID" EXIT
wait
