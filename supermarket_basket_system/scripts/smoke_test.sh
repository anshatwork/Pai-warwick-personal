#!/usr/bin/env bash
# Smoke test: start the real API server, load the sample CSV and check that the
# main endpoints answer. Run from the project folder. WARNING: it re-imports the
# CSV, so it wipes edits in the database named in config.ini.
set -euo pipefail

PORT="${PORT:-8765}"
BASE="http://127.0.0.1:${PORT}/api"

# Routes need a signed-in user: create a manager and take a session token from the CLI.
python main.py user add smoke-manager@example.com --role manager > /dev/null 2>&1 || true
TOKEN="$(python main.py user token smoke-manager@example.com)"

python -m uvicorn api.main:app --port "$PORT" > uvicorn.log 2>&1 &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 30); do
  curl -fs "$BASE/health" > /dev/null && break
  sleep 1
done

check() {  # check <method> <path> <expected status>
  status=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -X "$1" "$BASE$2")
  if [ "$status" != "$3" ]; then
    echo "FAIL $1 $2 -> $status (expected $3)"; cat uvicorn.log; exit 1
  fi
  echo "ok   $1 $2 -> $status"
}

check GET  /health 200
check GET  /auth/me 200
status=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/summary")
[ "$status" = "401" ] || { echo "FAIL GET /summary without a token -> $status (expected 401)"; exit 1; }
echo "ok   GET /summary without a token -> 401"
check POST "/import?confirm=true" 200
check GET  /summary 200
check GET  "/items?limit=5" 200
check GET  "/records?limit=5" 200
check GET  "/pairs/top?k=3" 200
check GET  "/itemsets?min_support=20" 200
check GET  "/items/search?q=mil" 200
check GET  "/benchmarks?repeats=1" 200
check GET  "/export/csv?dataset=items" 200
check GET  "/export/report.xlsx" 200
check GET  "/charts/top-items.png" 200
check GET  "/charts/network.png?focus=whole%20milk" 200
check GET  "/graph/clusters?min_weight=50" 200
check GET  "/items/no-such-item/also-bought" 404
check GET  "/items?limit=0" 422
echo "Smoke test passed"
