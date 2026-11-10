#!/usr/bin/env bash
# Health verification. Usage: verify.sh [base_url] [attempts]   Exit 0 only if the stack is healthy.
set -uo pipefail
URL="${1:-http://localhost:${HTTP_PORT:-8080}}"; TRIES="${2:-30}"
for i in $(seq 1 "$TRIES"); do
  if curl -fsS "$URL/health/ready" | grep -q '"database":"ok"' && curl -fsS -o /dev/null "$URL/"; then
    echo "healthy after $i attempt(s)"; exit 0
  fi
  sleep 2
done
echo "UNHEALTHY: $URL did not become ready" >&2; exit 1
