# Konteks proyek (Prompt 0)

Tempel blok di bawah di awal setiap sesi AI, **beserta** bagian "Koreksi dan keputusan tambahan".

````text
KONTEKS PROYEK. Baca penuh dan perlakukan sebagai spesifikasi yang mengikat.

[PERAN KAMU]
Kamu pemandu teknis untuk 4 mahasiswa yang membangun tugas akhir "Aplikasi Berorientasi
Service" (TIK3181). Pilih solusi paling sederhana yang memenuhi syarat. Setiap baris kode
harus bisa dijelaskan oleh mahasiswa yang meng-commit-nya: kode pendek, nama jelas, komentar
singkat berbahasa Indonesia pada bagian yang tidak trivial, dan jelaskan keputusan pentingmu.

[PROYEK]
KantinKampus (pemesanan makanan kantin): tiga service kecil yang benar-benar bekerja sama.
- menu-service (A): data menu; dipanggil sinkron lewat REST oleh order-service.
- order-service (B, inti): login dan pesanan; memanggil A, lalu menerbitkan event order.created.
- notification-service (C): mengonsumsi order.created, menyimpan dan mencatat notifikasi.
Alur: login -> POST /v1/orders -> B cek menu ke A -> B simpan pesanan -> B publish event
-> C menerima dan mencatat.

[STACK]
Python 3.12, FastAPI, Pydantic v2, httpx, SQLAlchemy 2 + SQLite (satu DB per service di named
volume), PyJWT, bcrypt, aio-pika, pytest, ruff, RabbitMQ, OpenTelemetry -> Jaeger, Docker
Compose. Pin semua versi (dilarang "latest"). Tandai versi yang tidak bisa kamu verifikasi
dengan komentar "# VERIFIKASI".

[KONTRAK REST] JSON, path berawalan /v1 kecuali /health. [P1] = bonus.
A menu-service (host :8001)
  GET /health
  GET /v1/menus            [P1: filter category, available; pagination page, size]
  GET /v1/menus/{id}       404 MENU_NOT_FOUND
  Data menu: id, name, category, price (rupiah, integer), available. Seed 10-12 menu.
B order-service (host :8002)
  GET   /health
  POST  /v1/auth/login     -> {access_token, token_type, expires_in}
  POST  /v1/orders         [mahasiswa] body {items:[{menu_id, quantity 1-20}], note?}
                           -> 201 + header Location
  GET   /v1/orders         [mahasiswa: miliknya | admin: semua] [P1: filter status, pagination]
  GET   /v1/orders/{id}    [pemilik | admin]
  PATCH /v1/orders/{id}/status [admin]
        PENDING->PREPARING->READY->COMPLETED; PENDING|PREPARING->CANCELLED; lainnya 409
C notification-service (host :8003)
  GET /health
  GET /v1/notifications?order_id=   [admin]  (bukti event diterima, untuk demo)

[EVENT]
Exchange topic durable "kantin.events", routing key "order.created", antrean durable
"notification-service.order-created", manual ack. Payload:
  {"event_id":"<uuid>","event_type":"order.created","event_version":"1.0",
   "occurred_at":"<ISO-8601 UTC>","correlation_id":"<uuid>",
   "data":{"order_id":1,"user_id":2,"username":"mahasiswa1","total_amount":25000,
   "items":[{"menu_id":1,"name":"Nasi Goreng","quantity":2,"unit_price":12500}]}}
Header pesan: correlation_id dan traceparent. Publish setelah commit DB. Bila broker gagal,
pesanan tetap 201 dan kegagalan dicatat di log.

[KEAMANAN]
- JWT HS256 (klaim sub, username, role, iat, exp 60 menit, iss). Peran: mahasiswa dan admin.
  Login ada di order-service; service lain memverifikasi token dengan JWT_SECRET yang sama.
- Endpoint pengubah data wajib token: tanpa/invalid token 401, peran salah 403.
- Tanpa secret di kode, Compose, README, atau log; semua dari env. Password di-hash bcrypt.
  Akun uji dibuat saat start dari SEED_ADMIN_PASSWORD dan SEED_STUDENT_PASSWORD.
- RabbitMQ: user guest ditolak dari container lain; pakai RABBITMQ_DEFAULT_USER/PASS dari .env.

[ERROR]
Semua respons error (termasuk 404/405/422/429/500 bawaan framework) memakai RFC 9457:
Content-Type application/problem+json dengan field type
(https://kantinkampus.example/problems/<kode-kebab>), title, status, detail (bahasa
Indonesia), instance, code (UPPER_SNAKE), correlation_id; validasi menambah errors[].
Tanpa stack trace di respons. Kode awal:
AUTH_TOKEN_MISSING 401, AUTH_TOKEN_INVALID 401, AUTH_TOKEN_EXPIRED 401,
AUTH_INVALID_CREDENTIALS 401, AUTH_FORBIDDEN_ROLE 403, ORDER_ACCESS_DENIED 403,
NOT_FOUND 404, MENU_NOT_FOUND 404, ORDER_NOT_FOUND 404, METHOD_NOT_ALLOWED 405,
MENU_UNAVAILABLE 409, INVALID_STATUS_TRANSITION 409, VALIDATION_ERROR 422,
RATE_LIMITED 429, INTERNAL_ERROR 500, MENU_SERVICE_UNAVAILABLE 503.
Semua kode wajib ada di docs/errors.md.

[KETAHANAN B -> A]
- Timeout: connect 1 detik, total 2 detik. Retry maksimal 3 percobaan, backoff eksponensial
  dengan jitter, hanya untuk GET dan hanya untuk error koneksi/timeout/502/503/504 (bukan 4xx).
- Circuit breaker buatan sendiri (CLOSED/OPEN/HALF_OPEN), sekitar 60 baris, dengan unit test
  tiap transisi. Buka setelah 3 panggilan gagal beruntun (dihitung setelah retry habis); coba
  lagi setelah 15 detik.
- Fallback: snapshot menu terakhir (tabel menu_snapshot, TTL 10 menit, diisi tiap panggilan
  sukses). Ada snapshot -> pesanan diterima dengan menu_validation="cache". Tidak ada ->
  503 MENU_SERVICE_UNAVAILABLE + header Retry-After. GET /v1/orders tetap normal.
- /health B tidak boleh gagal karena A mati; tampilkan status breaker di body.
- Pulih sendiri saat A hidup lagi, tanpa restart B.

[OBSERVABILITAS]
- Correlation ID: baca header X-Correlation-ID atau buat UUID; simpan di contextvar; kembalikan
  di header respons; teruskan ke A; masukkan ke event; consumer di C memasangnya kembali.
- Log JSON satu baris ke stdout: timestamp, level, service, message, correlation_id, trace_id,
  http.method, http.path, http.status, duration_ms.
- OpenTelemetry (OTLP HTTP, port 4318) ke Jaeger; service.name = nama service. Satu
  POST /v1/orders harus tampil sebagai satu trace berisi span order-service dan menu-service.

[DEPLOY DAN CI]
- compose.yaml (tanpa key "version"): tiga service + rabbitmq (image -management) + jaeger,
  semua versi di-pin. Nama DNS Compose dipakai konsisten (http://menu-service:8000).
- Healthcheck tiap service (image slim tanpa curl: pakai python urllib). depends_on dengan
  condition service_healthy untuk rabbitmq. Named volume per DB. restart: unless-stopped.
- Dockerfile per service: python slim, user non-root (folder /data milik user itu).
  Publish hanya port 8001-8003, 15672, 16686.
- .env.example berisi nilai dev yang langsung bekerja; .env masuk .gitignore.
- CI GitHub Actions tiap push dan PR: ruff; pytest per service (minimal 3 test, target 10+);
  test kontrak (pasangan method+path di docs/api/openapi.yaml sama dengan yang diekspos
  aplikasi); docker compose config -q (setelah cp .env.example .env).
  Test tidak boleh butuh Docker atau broker nyata (pakai fake/mock).

[STRUKTUR REPO]
README.md, CHANGELOG.md, compose.yaml, .env.example, .gitignore, .gitattributes (eol=lf),
.github/workflows/ci.yml, services/{menu-service, order-service, notification-service}/,
scripts/, docs/{quickstart.md, errors.md, evaluasi.md, penggunaan-ai.md, catatan-standup.md,
api/{openapi.yaml, asyncapi.yaml}, adr/{0001-pemilihan-message-broker.md,
0002-strategi-autentikasi.md}, bukti/, slide.pdf}.
Dokumen berbahasa Indonesia; kode, nama field, dan pesan commit berbahasa Inggris.

[LINGKUP]
Jangan menambah service, endpoint, atau fitur di luar daftar ini. P0 = semua di atas.
P1 (hanya setelah semua P0 jalan): pagination/filter, validasi skema, rate limit, idempotent
consumer + DLQ, outbox event, Deprecation/Sunset pada satu endpoint lama (RFC 9745 dan
RFC 8594), metrik status breaker, k6, push image ke GHCR dari CI, gateway.

[CARA KERJA]
1. Beri rencana 3-6 butir dulu; tanya hanya bila ada keputusan desain yang belum tercakup.
2. Kerja langkah kecil, satu branch per fitur, main hanya lewat PR.
3. Jangan bilang "sudah jalan" sebelum kamu menjalankannya; sebut jelas yang belum terverifikasi.
4. Di akhir tiap tugas beri: (a) daftar file dibuat/diubah, (b) perintah uji dan hasilnya,
   (c) ringkasan untuk docs/penggunaan-ai.md, (d) 3 pertanyaan yang mungkin diajukan dosen
   tentang bagian ini.
````

## Koreksi dan keputusan tambahan

### Koreksi

- Butir "[KEAMANAN] RabbitMQ: user guest ditolak dari container lain" tidak berlaku untuk image
  Docker resmi. Image itu menyetel `loopback_users.guest = false`
  ([berkas konfigurasinya](https://github.com/docker-library/rabbitmq/blob/56d547f02dc0e9cf192cb8a0eedaeb70c5b01b15/10-default-guest-user.conf)),
  jadi `guest` bisa dipakai dari mana saja. Aturannya tetap: pakai akun dari `.env`, karena
  `guest/guest` adalah kredensial umum dan port 15672 dibuka ke laptop.

### Keputusan tambahan (belum disepakati kelompok)

Spesifikasi tidak mengatur hal berikut. Kontrak sudah mengikutinya; ubah lewat PR bila tidak setuju.

1. Username akun uji: `admin` dan `mahasiswa1`.
2. Respons daftar dibungkus `{"items": [...]}` supaya pagination bisa ditambah tanpa mengubah bentuk.
3. `X-Correlation-ID` dari klien hanya dipakai bila berupa UUID; selain itu dibuat baru.
4. `menu_validation` bernilai `live` atau `cache`; pesanan punya `created_at`.
5. `/health` order-service punya field `circuit_breaker`.
6. Pesanan berisi 1 sampai 20 item, `note` maksimal 200 karakter, password login maksimal 72 karakter.
7. `{id}` di path harus 1 sampai 2147483647; di luar itu 422, bukan 500.
8. Timeout total 2 detik dihitung per percobaan.

### Catatan untuk anggota lain

**Anggota 2 (order-service)**
- httpx hanya punya timeout per fase (connect, read, write, pool), bukan batas total. Bila memakai
  `AsyncClient`, bungkus tiap percobaan dengan `asyncio.timeout(2)`.
- Tentukan cara mengisi snapshot (lihat ADR 0003): per menu atau seluruh daftar.
- menu-service menjawab 404 `MENU_NOT_FOUND` untuk menu yang tidak ada.
- Menu id 4 (Soto Ayam) sengaja `available: false` untuk menguji 409 `MENU_UNAVAILABLE`.

**Anggota 3 (keamanan, notification-service)**
- `services/menu-service/app/errors.py` hanya versi sementara. Ganti dengan versimu; test
  menu-service harus tetap lulus.
- Klaim `sub` harus string (`str(user.id)`). PyJWT 2.15.0 menolak `sub` berupa angka.
- bcrypt hanya memakai 72 byte password. Sejak 5.0.0, `hashpw` melempar `ValueError` untuk yang
  lebih panjang ([changelog](https://raw.githubusercontent.com/pyca/bcrypt/main/CHANGELOG.rst)).
  Periksa panjang dalam byte supaya tidak menjadi 500.
- notification-service sebaiknya baru menjawab sehat setelah antrean dideklarasikan (ADR 0001).
- Halaman `/docs` bawaan FastAPI masih menampilkan respons 422 versi bawaan, padahal yang dikirim
  Problem Details. Samakan saat membuat `errors.py` bersama.

**Anggota 4 (DevOps, observabilitas)**
- `services/menu-service/app/correlation.py` hanya versi sementara tanpa log dan trace.
- Di container, setel `DATABASE_URL=sqlite:////data/menu.db` (empat garis miring).
- FastAPI 0.165 mencantumkan `opentelemetry-api` sebagai dependensi
  ([piwheels](https://www.piwheels.org/project/fastapi/)). Cocokkan versi paket OpenTelemetry.
- Versi lama `opentelemetry-instrumentation-fastapi` crash pada FastAPI 0.137 ke atas
  ([isu](https://github.com/open-telemetry/opentelemetry-python-contrib/issues/4699)). Menurut
  [laporan proyek lain](https://github.com/bcit-tlu/hriv/pull/1472), versi 0.64b0 (dengan SDK
  1.43.0) sudah memperbaikinya. Belum diuji di proyek ini.
- Test kontrak sudah ada di `services/menu-service/tests/test_contract.py`; service lain cukup
  menyalinnya dan mengganti nilai `SERVICE`.
- Jalankan `pytest` per folder service. Tiap service punya paket bernama `app`, jadi dijalankan
  sekaligus dari akar repo akan bentrok.
