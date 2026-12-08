#!/usr/bin/env bash
# Skenario demo Kantin Kampus UNSRAT:
#   login -> pesanan -> notifikasi -> 401 -> 403 -> matikan menu-service
#   -> pesanan tetap dijawab -> nyalakan lagi -> pulih sendiri.
#
# Jalankan:       bash scripts/demo.sh          (DEMO_PAUSE=1 untuk berhenti di tiap langkah)
# Simpan bukti:   bash scripts/demo.sh | tee docs/bukti/demo-output.txt
# Prasyarat:      sistem sudah hidup (docker compose up -d --build --wait) dan file .env ada.
# Di Windows jalankan lewat Git Bash atau WSL.
#
# ASUMSI kontrak (samakan dengan docs/api/openapi.yaml; ubah di bagian KONFIGURASI bila beda):
#   - POST /v1/auth/login menerima JSON {"username","password"} dan menjawab {"access_token": "..."}
#   - akun uji: admin dan mahasiswa UNSRAT (heavenly, risha, stacy), password dari SEED_ADMIN_PASSWORD / SEED_STUDENT_PASSWORD
#   - POST /v1/orders menjawab 201 dengan header Location: .../v1/orders/<id>
#   - jawaban fallback saat menu-service mati memuat "menu_validation":"cache"
#   - PATCH /v1/orders/<id>/status menerima {"status":"PREPARING"}
#   - GET /v1/notifications?order_id=<id> memuat "order_id":<id> setelah event diterima
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# ---------- KONFIGURASI ----------
if [[ -f .env ]]; then
  set -a
  eval "$(tr -d '\r' < .env)" # tr: kebal terhadap akhir baris Windows (CRLF)
  set +a
fi

ADMIN_USER="${ADMIN_USER:-admin}"
STUDENT_USER="${STUDENT_USER:-heavenly}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-${SEED_ADMIN_PASSWORD:-}}"
STUDENT_PASSWORD="${STUDENT_PASSWORD:-${SEED_STUDENT_PASSWORD:-}}"
MENU_URL="${MENU_URL:-http://localhost:8001}"
ORDER_URL="${ORDER_URL:-http://localhost:8002}"
NOTIF_URL="${NOTIF_URL:-http://localhost:8003}"
MENU_ID="${MENU_ID:-1}"
DEMO_PAUSE="${DEMO_PAUSE:-0}"
RECOVERY_TIMEOUT="${RECOVERY_TIMEOUT:-60}"   # detik menunggu pulih
RECOVERY_INTERVAL="${RECOVERY_INTERVAL:-3}"  # jeda antar percobaan, detik
ORDER_JSON="{\"items\":[{\"menu_id\":${MENU_ID},\"quantity\":2}],\"note\":\"demo\"}"

if [[ -z "$ADMIN_PASSWORD" || -z "$STUDENT_PASSWORD" ]]; then
  echo "SEED_ADMIN_PASSWORD / SEED_STUDENT_PASSWORD kosong. Jalankan dulu: cp .env.example .env" >&2
  exit 1
fi

# ---------- TAMPILAN ----------
if [[ -t 1 ]]; then
  BOLD=$'\033[1m'; GREEN=$'\033[32m'; RED=$'\033[31m'; YELLOW=$'\033[33m'; RESET=$'\033[0m'
else
  BOLD=""; GREEN=""; RED=""; YELLOW=""; RESET=""
fi
STEP=0
PASSED=0
FAILED=0

pause() {
  if [[ "$DEMO_PAUSE" == "1" ]]; then
    read -r -p "   Tekan Enter untuk lanjut... " _ || true
  fi
}
step() { STEP=$((STEP + 1)); printf '\n%s== Langkah %d: %s ==%s\n' "$BOLD" "$STEP" "$1" "$RESET"; pause; }
info() { printf '   %s\n' "$*"; }
pass() { PASSED=$((PASSED + 1)); printf '   %s[LULUS]%s %s\n' "$GREEN" "$RESET" "$*"; }
fail() { FAILED=$((FAILED + 1)); printf '   %s[GAGAL]%s %s\n' "$RED" "$RESET" "$*"; }
warn() { printf '   %s[CATATAN]%s %s\n' "$YELLOW" "$RESET" "$*"; }
die() {
  fail "$*"
  printf '\n%s== Ringkasan ==%s\n   %d pemeriksaan lulus, %d gagal. Demo dihentikan.\n' "$BOLD" "$RESET" "$PASSED" "$FAILED"
  exit 1
}

# ---------- HTTP ----------
BODY_FILE="$(mktemp)"
HEADER_FILE="$(mktemp)"
trap 'rm -f "$BODY_FILE" "$HEADER_FILE"' EXIT
STATUS=""
BODY=""

# call METHOD URL [TOKEN] [JSON]  -> mengisi STATUS dan BODY (STATUS 000 = tidak ada jawaban)
call() {
  local method="$1" url="$2" token="${3:-}" payload="${4:-}"
  local args=(-sS --max-time 20 -o "$BODY_FILE" -D "$HEADER_FILE" -w '%{http_code}' -X "$method" "$url")
  if [[ -n "$token" ]]; then args+=(-H "Authorization: Bearer $token"); fi
  if [[ -n "$payload" ]]; then args+=(-H 'Content-Type: application/json' -d "$payload"); fi
  : > "$BODY_FILE"
  : > "$HEADER_FILE"
  STATUS="$(curl "${args[@]}" 2>/dev/null || true)"
  BODY="$(cat "$BODY_FILE")"
  if [[ -z "$STATUS" ]]; then STATUS="000"; fi
}

# json_string NAMA_FIELD: baca JSON dari stdin, cetak nilai string pertama dari field itu
json_string() {
  sed -n "s/.*\"$1\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p" | head -n 1
}

# header_value NAMA: nilai header dari respons terakhir (tanpa CR)
header_value() {
  { grep -i "^$1:" "$HEADER_FILE" || true; } | head -n 1 | sed 's/^[^:]*:[[:space:]]*//' | tr -d '\r'
}

expect_status() { # expect_status KODE DESKRIPSI
  if [[ "$STATUS" == "$1" ]]; then pass "$2 -> HTTP $STATUS"; else fail "$2 -> HTTP $STATUS (diharapkan $1)"; fi
}
show_body() { info "jawaban: ${BODY:0:300}"; }

# ---------- SKENARIO ----------
step "Pemeriksaan awal: ketiga service sehat"
for pair in "menu-service|$MENU_URL" "order-service|$ORDER_URL" "notification-service|$NOTIF_URL"; do
  call GET "${pair#*|}/health"
  expect_status 200 "${pair%%|*} /health"
done
if (( FAILED > 0 )); then
  die "sistem belum siap. Jalankan: docker compose up -d --build --wait"
fi

step "Login sebagai admin dan mahasiswa"
call POST "$ORDER_URL/v1/auth/login" "" "{\"username\":\"$ADMIN_USER\",\"password\":\"$ADMIN_PASSWORD\"}"
expect_status 200 "login admin ($ADMIN_USER)"
ADMIN_TOKEN="$(printf '%s' "$BODY" | json_string access_token)"
call POST "$ORDER_URL/v1/auth/login" "" "{\"username\":\"$STUDENT_USER\",\"password\":\"$STUDENT_PASSWORD\"}"
expect_status 200 "login mahasiswa ($STUDENT_USER)"
STUDENT_TOKEN="$(printf '%s' "$BODY" | json_string access_token)"
if [[ -z "$ADMIN_TOKEN" || -z "$STUDENT_TOKEN" ]]; then
  die "access_token tidak terbaca dari jawaban login (periksa format body login)"
fi
info "token admin: ${ADMIN_TOKEN:0:12}...  token mahasiswa: ${STUDENT_TOKEN:0:12}..."

step "Mahasiswa membuat pesanan (menu-service hidup, snapshot menu terisi)"
call POST "$ORDER_URL/v1/orders" "$STUDENT_TOKEN" "$ORDER_JSON"
expect_status 201 "POST /v1/orders"
show_body
LOCATION="$(header_value Location)"
ORDER_ID="${LOCATION##*/}"
if [[ "$ORDER_ID" =~ ^[0-9]+$ ]]; then
  pass "header Location memuat id pesanan ($ORDER_ID)"
else
  die "header Location tidak memuat id pesanan (nilai: '$LOCATION')"
fi

step "Notifikasi tercatat di notification-service (event order.created)"
FOUND=0
FOUND_PATTERN="\"order_id\"[[:space:]]*:[[:space:]]*${ORDER_ID}([^0-9]|\$)"
for _ in 1 2 3 4 5 6 7 8 9 10; do
  call GET "$NOTIF_URL/v1/notifications?order_id=$ORDER_ID" "$ADMIN_TOKEN"
  if [[ "$STATUS" == "200" && "$BODY" =~ $FOUND_PATTERN ]]; then FOUND=1; break; fi
  sleep 1
done
if (( FOUND )); then
  pass "notifikasi untuk pesanan $ORDER_ID tercatat"
  show_body
else
  fail "notifikasi pesanan $ORDER_ID belum tercatat setelah 10 detik (HTTP $STATUS). Periksa: docker compose logs notification-service"
fi

step "Tanpa token: pesanan harus ditolak (401, format Problem Details)"
call POST "$ORDER_URL/v1/orders" "" "$ORDER_JSON"
expect_status 401 "POST /v1/orders tanpa token"
if header_value Content-Type | grep -qi 'application/problem+json'; then
  pass "Content-Type application/problem+json (RFC 9457)"
else
  fail "Content-Type bukan application/problem+json"
fi
show_body

step "Peran salah: mahasiswa mengubah status pesanan harus ditolak (403)"
call PATCH "$ORDER_URL/v1/orders/$ORDER_ID/status" "$STUDENT_TOKEN" '{"status":"PREPARING"}'
expect_status 403 "PATCH status oleh mahasiswa"
show_body
call PATCH "$ORDER_URL/v1/orders/$ORDER_ID/status" "$ADMIN_TOKEN" '{"status":"PREPARING"}'
expect_status 200 "PATCH status oleh admin (pembanding)"

step "Matikan menu-service (simulasi kegagalan)"
if ! docker compose stop menu-service; then die "docker compose stop menu-service gagal"; fi
call GET "$MENU_URL/health"
if [[ "$STATUS" == "000" ]]; then pass "menu-service tidak menjawab (mati)"; else fail "menu-service masih menjawab HTTP $STATUS"; fi

step "Order-service tetap menjawab saat menu-service mati"
call POST "$ORDER_URL/v1/orders" "$STUDENT_TOKEN" "$ORDER_JSON"
expect_status 201 "POST /v1/orders saat menu-service mati"
show_body
if [[ "$BODY" == *'"cache"'* ]]; then
  pass 'menu divalidasi dari snapshot (menu_validation="cache")'
else
  fail 'jawaban tidak menandai menu_validation="cache"'
fi
call GET "$ORDER_URL/v1/orders" "$STUDENT_TOKEN"
expect_status 200 "GET /v1/orders tetap normal"
for _ in 1 2; do # dua pesanan lagi: tiga kegagalan beruntun membuka circuit breaker
  call POST "$ORDER_URL/v1/orders" "$STUDENT_TOKEN" "$ORDER_JSON"
  info "pesanan tambahan -> HTTP $STATUS"
done
call GET "$ORDER_URL/health"
expect_status 200 "order-service /health tetap 200 walau menu-service mati"
if [[ "$BODY" == *OPEN* ]]; then
  pass "circuit breaker OPEN terlihat di /health"
else
  warn "status OPEN tidak terbaca di /health: ${BODY:0:200}"
fi

step "Nyalakan kembali menu-service; sistem harus pulih sendiri (order-service TIDAK di-restart)"
if ! docker compose start menu-service; then die "docker compose start menu-service gagal"; fi
START_TS="$(date +%s)"
RECOVERED=0
while (( $(date +%s) - START_TS < RECOVERY_TIMEOUT )); do
  call POST "$ORDER_URL/v1/orders" "$STUDENT_TOKEN" "$ORDER_JSON"
  if [[ "$STATUS" == "201" && "$BODY" != *'"cache"'* ]]; then RECOVERED=1; break; fi
  info "belum pulih (HTTP $STATUS, jawaban: ${BODY:0:80}); coba lagi dalam ${RECOVERY_INTERVAL} detik..."
  sleep "$RECOVERY_INTERVAL"
done
ELAPSED=$(( $(date +%s) - START_TS ))
if (( RECOVERED )); then
  pass "pulih otomatis dalam ${ELAPSED} detik; pesanan divalidasi langsung ke menu-service (catat untuk docs/evaluasi.md)"
else
  fail "belum pulih setelah ${RECOVERY_TIMEOUT} detik"
fi
call GET "$ORDER_URL/health"
info "health order-service: ${BODY:0:200}"

printf '\n%s== Ringkasan ==%s\n   %d pemeriksaan lulus, %d gagal\n' "$BOLD" "$RESET" "$PASSED" "$FAILED"
if (( FAILED > 0 )); then exit 1; fi
