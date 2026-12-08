#!/usr/bin/env bash
# Mengumpulkan bukti teks ke docs/bukti/ sekaligus memverifikasi:
#   1. docker compose ps tidak memuat service unhealthy/starting
#   2. satu POST /v1/orders menghasilkan log dengan correlation_id yang sama di ketiga service
#   3. trace terbaru order-service di Jaeger memuat span order-service DAN menu-service
#   4. trace_id pada log order-service sama dengan trace di Jaeger
# Prasyarat: sistem hidup (docker compose up -d --build --wait), .env ada, dan order-service sudah
# meneruskan ID korelasi ke menu-service serta ke event (lihat catatan integrasi observabilitas).
# Jalankan:  bash scripts/collect_evidence.sh
# Tangkapan layar Jaeger dan video cadangan dibuat manual; skrip ini mencetak langkahnya.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -f .env ]]; then
  set -a
  eval "$(tr -d '\r' < .env)"
  set +a
fi

ORDER_URL="${ORDER_URL:-http://localhost:8002}"
JAEGER_URL="${JAEGER_URL:-http://localhost:16686}"
OUT_DIR="${OUT_DIR:-docs/bukti}"
STUDENT_USER="${STUDENT_USER:-heavenly}"
STUDENT_PASSWORD="${STUDENT_PASSWORD:-${SEED_STUDENT_PASSWORD:-}}"
MENU_ID="${MENU_ID:-1}"
SETTLE_SECONDS="${SETTLE_SECONDS:-6}" # waktu tunggu: event diproses dan span dikirim ke Jaeger
SERVICES=(menu-service order-service notification-service)
FAILED=0

ok() { printf '[LULUS] %s\n' "$*"; }
bad() { FAILED=$((FAILED + 1)); printf '[GAGAL] %s\n' "$*"; }

if [[ -z "$STUDENT_PASSWORD" ]]; then
  echo "SEED_STUDENT_PASSWORD kosong. Jalankan dulu: cp .env.example .env" >&2
  exit 1
fi
mkdir -p "$OUT_DIR"

echo "== 1. docker compose ps =="
docker compose ps | tee "$OUT_DIR/compose-ps.txt"
if grep -Eqi 'unhealthy|starting' "$OUT_DIR/compose-ps.txt"; then
  bad "ada service yang unhealthy atau masih starting"
else
  ok "tidak ada service unhealthy/starting (Jaeger tanpa healthcheck tampil 'running')"
fi

echo
echo "== 2. Satu pesanan dengan ID korelasi yang kita tentukan =="
CID="bukti-$(date +%Y%m%d-%H%M%S)"
LOGIN_RESPONSE="$(curl -sS -X POST "$ORDER_URL/v1/auth/login" -H 'Content-Type: application/json' \
  -d "{\"username\":\"$STUDENT_USER\",\"password\":\"$STUDENT_PASSWORD\"}")"
TOKEN="$(printf '%s' "$LOGIN_RESPONSE" | sed -n 's/.*"access_token"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
if [[ -z "$TOKEN" ]]; then
  echo "Login gagal atau access_token tidak terbaca: ${LOGIN_RESPONSE:0:200}" >&2
  exit 1
fi
HEADERS_FILE="$(mktemp)"
trap 'rm -f "$HEADERS_FILE"' EXIT
STATUS="$(curl -sS -o /dev/null -D "$HEADERS_FILE" -w '%{http_code}' -X POST "$ORDER_URL/v1/orders" \
  -H "Authorization: Bearer $TOKEN" -H "X-Correlation-ID: $CID" -H 'Content-Type: application/json' \
  -d "{\"items\":[{\"menu_id\":${MENU_ID},\"quantity\":1}],\"note\":\"bukti\"}")"
if [[ "$STATUS" == "201" ]]; then ok "POST /v1/orders -> 201 (X-Correlation-ID: $CID)"; else bad "POST /v1/orders -> HTTP $STATUS (diharapkan 201)"; fi
ECHOED="$({ grep -i '^x-correlation-id:' "$HEADERS_FILE" || true; } | tr -d '\r' | sed 's/^[^:]*:[[:space:]]*//')"
if [[ "$ECHOED" == "$CID" ]]; then ok "header respons mengembalikan ID korelasi yang sama"; else bad "header respons X-Correlation-ID='$ECHOED' (diharapkan '$CID')"; fi
echo "Menunggu ${SETTLE_SECONDS} detik (event diproses, span dikirim ke Jaeger)..."
sleep "$SETTLE_SECONDS"

echo
echo "== 3. Log ber-correlation_id di ketiga service =="
LOG_FILE="$OUT_DIR/log-correlation-$CID.txt"
docker compose logs --no-color --tail 500 menu-service order-service notification-service 2>&1 \
  | grep -F "$CID" > "$LOG_FILE" || true
for service in "${SERVICES[@]}"; do
  count="$(grep -c "\"service\": *\"$service\"" "$LOG_FILE" || true)"
  if [[ "${count:-0}" -ge 1 ]]; then
    ok "$service: $count baris log dengan correlation_id $CID"
  else
    bad "$service: tidak ada log dengan correlation_id $CID"
  fi
done
echo "Bukti tersimpan di $LOG_FILE"

echo
echo "== 4. Trace di Jaeger (B -> A) =="
TRACE_JSON="$(curl -sS "$JAEGER_URL/api/traces?service=order-service&limit=1&lookback=1h" || true)"
TRACE_ID="$({ printf '%s' "$TRACE_JSON" | grep -o '"traceID":"[^"]*"' || true; } | head -n 1 | sed 's/.*:"\(.*\)"/\1/')"
TRACE_SERVICES="$({ printf '%s' "$TRACE_JSON" | grep -o '"serviceName":"[^"]*"' || true; } | sed 's/.*:"\(.*\)"/\1/' | sort -u)"
if [[ -z "$TRACE_ID" ]]; then
  bad "tidak ada trace order-service di Jaeger ($JAEGER_URL). Periksa OTEL_EXPORTER_OTLP_ENDPOINT dan log order-service"
else
  for service in order-service menu-service; do
    if grep -qx "$service" <<< "$TRACE_SERVICES"; then ok "trace $TRACE_ID memuat span $service"; else bad "trace $TRACE_ID tidak memuat span $service"; fi
  done
  LOG_TRACE_ID="$({ grep "\"service\": *\"order-service\"" "$LOG_FILE" | grep -o '"trace_id": *"[0-9a-f]\{32\}"' || true; } | head -n 1 | grep -o '[0-9a-f]\{32\}' || true)"
  if [[ -n "$LOG_TRACE_ID" && "$LOG_TRACE_ID" == "$TRACE_ID" ]]; then
    ok "trace_id pada log order-service sama dengan trace di Jaeger"
  else
    bad "trace_id log order-service ('${LOG_TRACE_ID:-kosong}') berbeda dengan trace Jaeger ('$TRACE_ID')"
  fi
  {
    echo "trace_id : $TRACE_ID"
    echo "url      : $JAEGER_URL/trace/$TRACE_ID"
    echo "service  : $(echo "$TRACE_SERVICES" | tr '\n' ' ')"
  } > "$OUT_DIR/jaeger-trace-ringkasan.txt"
  echo "Ringkasan tersimpan di $OUT_DIR/jaeger-trace-ringkasan.txt"
fi

echo
echo "== Langkah manual =="
echo "1. Buka ${JAEGER_URL}/trace/${TRACE_ID:-<trace_id>} lalu tangkap layar; simpan sebagai $OUT_DIR/jaeger-trace.png"
echo "   (nama service order-service dan menu-service harus terlihat pada span)."
echo "2. Jalankan:  bash scripts/demo.sh | tee $OUT_DIR/demo-output.txt"
echo "3. Rekam video cadangan maksimal 5 menit, kompres, simpan sebagai $OUT_DIR/video-cadangan.mp4 (lihat $OUT_DIR/README.md)."

echo
if (( FAILED > 0 )); then
  echo "$FAILED pemeriksaan gagal."
  exit 1
fi
echo "Semua pemeriksaan lulus."
