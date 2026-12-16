#!/usr/bin/env bash
# Start the pension demo: pension service, payments service, verification agent, then the Streamlit app.
# Reuses a service that is already running. Ctrl-C stops everything this script started.
#   scripts/run_demo.sh            start everything
#   scripts/run_demo.sh --reset    also restore the fictional demo data
#   STREAMLIT_PORT=8502 scripts/run_demo.sh
set -euo pipefail
cd "$(dirname "$0")/.."

RUN=.run
mkdir -p "$RUN"
STARTED=()

cleanup() {
  for pid in ${STARTED[@]+"${STARTED[@]}"}; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT INT TERM

up() { curl -s -m 1 -o /dev/null -f "http://127.0.0.1:$1$2"; }

start_service() {  # name module port health-path
  local name=$1 module=$2 port=$3 path=$4
  if up "$port" "$path"; then echo "• $name already running on :$port (reusing)"; return; fi
  poetry run python -m "$module" >"$RUN/$name.log" 2>&1 &
  STARTED+=("$!")
  for _ in $(seq 1 60); do
    if up "$port" "$path"; then echo "• $name ready on :$port"; return; fi
    sleep 0.5
  done
  echo "✗ $name did not start; see $RUN/$name.log" >&2
  exit 1
}

start_service pension      ai_chat_2026_12.services.pension_mcp.server       8001 /health
start_service payments     ai_chat_2026_12.services.payments_mcp.server      8002 /health
start_service verification ai_chat_2026_12.services.verification_a2a.server  8003 /.well-known/agent-card.json

if [[ "${1:-}" == "--reset" ]]; then
  curl -s -X POST http://127.0.0.1:8001/internal/reset >/dev/null
  curl -s -X POST http://127.0.0.1:8002/internal/reset >/dev/null
  echo "• demo data reset"
fi

PORT="${STREAMLIT_PORT:-8501}"
echo "• starting the app on http://localhost:${PORT}"
# The app's output is shown here and also kept in .run/app.log, like the services' logs.
poetry run streamlit run app.py --server.port "$PORT" --server.headless true 2>&1 | tee "$RUN/app.log"
