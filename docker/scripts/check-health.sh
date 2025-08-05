#!/bin/bash

set -euo pipefail

DOMAIN="digital-loop.cloud"
TIMEOUT=300
INTERVAL=10

FRONTEND_URL="https://${FRONTEND_NAME}.${DOMAIN}/login"
BACKEND_URL="https://${BACKEND_NAME}.${DOMAIN}/docs"
BACKEND_HEALTH_URL="https://${BACKEND_NAME}.${DOMAIN}/api/v1/health"

echo ""
echo "🔗 Deployment URLs"
echo "                  "
echo "Frontend: $FRONTEND_URL"
echo "Backend Docs: $BACKEND_URL"
echo ""

echo "🚥 Running health checks with timeout of $TIMEOUT seconds..."

wait_for_url() {
  local url="$1"
  local name="$2"
  local start_time=$(date +%s)

  while true; do
    if curl -fsS --max-time 5 "$url" > /dev/null; then
      echo "✅ $name is reachable: $url"
      return 0
    fi

    now=$(date +%s)
    elapsed=$((now - start_time))
    if [ "$elapsed" -ge "$TIMEOUT" ]; then
      echo "❌ Timeout reached. $name is NOT reachable: $url"
      return 1
    fi

    echo "⏳ $name not reachable yet... retrying in $INTERVAL seconds"
    sleep "$INTERVAL"
  done
}

wait_for_url "$BACKEND_HEALTH_URL" "Backend Health"
wait_for_url "$FRONTEND_URL" "Frontend Login"