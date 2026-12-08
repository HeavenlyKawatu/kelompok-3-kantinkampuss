# Laporan Evaluasi Sistem KantinKampus

Dokumen ini merangkum hasil pengujian fungsional, ketahanan (*resilience*), keamanan, dan observabilitas sistem **KantinKampus (Kantin Kampus UNSRAT)**.

## 1. Ringkasan Hasil Pengujian End-to-End

Pengujian terintegrasi menggunakan `bash scripts/demo.sh` mencatat **19 dari 19 pemeriksaan lulus (0 gagal)**:
- Seluruh service (`menu-service`, `order-service`, `notification-service`) merespons endpoint `/health` dengan status HTTP `200`.
- Autentikasi `POST /v1/auth/login` untuk akun `admin` dan mahasiswa (`heavenly`) menghasilkan token JWT HS256 yang valid lintas service.
- Pembuatan pesanan (`POST /v1/orders`) pada kondisi normal memvalidasi harga dan ketersediaan langsung ke `menu-service` (`menu_validation: "live"`), menyimpan pesanan (`HTTP 201`), serta menerbitkan event `order.created` ke RabbitMQ hingga tercatat di `notification-service`.

## 2. Evaluasi Ketahanan (Retry, Circuit Breaker, dan Fallback Snapshot)

- **Parameter Ketahanan:** Timeout koneksi `1 detik`, timeout total `2 detik` per percobaan, maksimal `3` kali *retry* dengan *exponential backoff* + *jitter*, ambang buka *circuit breaker* **3 kali kegagalan beruntun**, `reset_timeout` **15 detik**, dan masa simpan cache snapshot menu **10 menit**.
- **Skenario Gangguan (`menu-service` dihentikan):**
  - `order-service` tetap beroperasi normal (`GET /health` tetap HTTP `200` dengan status `menu_breaker: "OPEN"`).
  - Permintaan `POST /v1/orders` tetap dilayani (`HTTP 201`) menggunakan data snapshot lokal (`menu_validation: "cache"`), dan `GET /v1/orders` tetap berjalan normal (`HTTP 200`).
- **Pemulihan Otomatis (*Self-Healing*):**
  - Setelah `menu-service` dijalankan kembali tanpa me-restart `order-service`, *circuit breaker* berpindah dari `OPEN` ke `HALF_OPEN` lalu kembali ke `CLOSED` dan pulih otomatis dalam **~14 detik** (sesuai konfigurasi `reset_timeout` 15 detik).

## 3. Keamanan dan Kepatuhan Error RFC 9457

- Permintaan tanpa header `Authorization` ditolak dengan HTTP `401` (`AUTH_TOKEN_MISSING`).
- Mahasiswa yang mencoba mengubah status pesanan (`PATCH /v1/orders/{id}/status`) ditolak dengan HTTP `403` (`AUTH_FORBIDDEN_ROLE`).
- Pemesanan item yang tidak tersedia (contoh: `Ayam Rica-Rica`) ditolak dengan HTTP `409` (`MENU_UNAVAILABLE`).
- Seluruh respons error dikembalikan dengan header `Content-Type: application/problem+json` lengkap dengan field `type`, `title`, `status`, `detail`, `instance`, `code`, dan `correlation_id` tanpa membocorkan *stack trace*.

## 4. Observabilitas (Structured Logging & Jaeger Tracing)

- Setiap permintaan membawa `X-Correlation-ID` yang diteruskan secara sinkron dari `order-service` ke `menu-service` maupun secara asinkron ke `notification-service` melalui header pesan RabbitMQ.
- Hasil pengamatan di Jaeger UI (`trace_id: 1b2918a3f09f1dea93654d482ecd3617`) menunjukkan satu alur `POST /v1/orders` terekam utuh lintas `order-service`, `menu-service`, dan `notification-service` dengan total durasi sekitar **~697 ms** (termasuk panggilan internal `GET /v1/menus/1` sekitar **~182 ms**).

## 5. Keterbatasan dan Rencana Pengembangan

- Penyimpanan data masih menggunakan SQLite per service; untuk lingkungan produksi dengan beberapa replika container disarankan migrasi ke PostgreSQL.
- Penerbitan event ke RabbitMQ dapat ditingkatkan dengan pola *transactional outbox* untuk menjamin pengiriman event apabila broker mengalami gangguan saat transaksi database berlangsung.