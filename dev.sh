#!/usr/bin/env bash
# Start the Archie backend (FastAPI, :8000) and frontend (Vite, :5173)
# together; Ctrl+C stops both. Installs dependencies on first run.
# Ports: ARCHIE_BACKEND_PORT (default 8000), ARCHIE_FRONTEND_PORT (5173).
set -euo pipefail
cd "$(dirname "$0")"
backend_port="${ARCHIE_BACKEND_PORT:-8000}"
frontend_port="${ARCHIE_FRONTEND_PORT:-5173}"
# The Vite dev server forwards /api here (overrides .env).
export ARCHIE_BACKEND_URL="http://127.0.0.1:${backend_port}"

command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }
command -v npm >/dev/null || { echo "Node.js 20+ and npm are required." >&2; exit 1; }
if ! docker info >/dev/null 2>&1; then
  echo "warning: Docker is not running; Run and Test will be unavailable." >&2
fi
[ -f .env ] || echo "note: no .env; using the offline Demo provider (see .env.example)." >&2

(cd backend && uv sync --quiet)
[ -d frontend/node_modules ] || (cd frontend && npm install)

pids=()
cleanup() {
  trap - INT TERM EXIT
  kill ${pids[@]+"${pids[@]}"} 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(cd backend && exec uv run uvicorn archie.api.app:create_app --factory --reload --port "$backend_port") &
pids+=($!)
(cd frontend && exec npm run dev -- --port "$frontend_port" --strictPort) &
pids+=($!)

echo "Archie: http://localhost:${frontend_port} (API http://127.0.0.1:${backend_port}/docs). Ctrl+C to stop."
# Stop both when either exits (portable to the bash 3.2 of macOS).
while kill -0 "${pids[0]}" 2>/dev/null && kill -0 "${pids[1]}" 2>/dev/null; do
  sleep 1
done
