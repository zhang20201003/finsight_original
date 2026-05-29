#!/usr/bin/env bash
set -euo pipefail

curl -sf "${REPORT_FINDER_HEALTH_URL:-http://127.0.0.1:8000/health}" >/dev/null && echo "report finder ok"
curl -sf "${PDF2MD_HEALTH_URL:-http://127.0.0.1:5000/api/health}" >/dev/null && echo "pdf parser ok"
curl -sf "http://127.0.0.1:${API_GATEWAY_PORT:-10081}/health" >/dev/null && echo "api gateway ok"
curl -sf "http://127.0.0.1:${FRONTEND_PORT:-5173}" >/dev/null && echo "web ok"

