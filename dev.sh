#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

if [ -x ".venv/bin/uvicorn" ]; then
    UVICORN=".venv/bin/uvicorn"
else
    UVICORN="uvicorn"
fi

PIDS=()

cleanup() {
    trap - INT TERM EXIT
    for pid in "${PIDS[@]}"; do
        kill "$pid" 2>/dev/null || true
    done
    wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

"$UVICORN" backend.main:app --reload &
PIDS+=($!)

(cd frontend && npm run dev) &
PIDS+=($!)

wait
