#!/usr/bin/env bash
# Dựng toàn bộ môi trường trên Linux và macOS. Thêm --reset để xóa dữ liệu Keycloak trước.
# Trên Windows dùng setup.ps1.
set -euo pipefail
cd "$(dirname "$0")"

if [ "${1:-}" = "--reset" ]; then
  docker compose down -v
fi
docker compose up -d --wait

[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
# Máy Linux mới còn thiếu thư viện hệ thống: CI đặt PLAYWRIGHT_FLAGS=--with-deps
.venv/bin/python -m playwright install ${PLAYWRIGHT_FLAGS:-} chromium

echo "Waiting for Keycloak..."
for _ in $(seq 120); do
  if curl -fs -m 5 http://127.0.0.1:9180/health/ready >/dev/null; then
    echo "Keycloak is ready: http://localhost:8180"
    exit 0
  fi
  sleep 2
done
echo "Keycloak not ready. See: docker compose logs keycloak" >&2
exit 1
