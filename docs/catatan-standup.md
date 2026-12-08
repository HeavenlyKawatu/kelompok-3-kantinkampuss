# Catatan standup

Diisi tiap hari, satu baris per anggota, singkat saja. Isi hanya yang benar-benar dikerjakan.

| Tanggal | Anggota | Sudah dikerjakan | Akan dikerjakan | Hambatan |
|---|---|---|---|---|
| 2026-12-05 | Riskha | Menyusun kontrak OpenAPI 3.1 & AsyncAPI 3.0, ADR 0001-0003, dan `menu-service` (12 menu Kantin Kampus UNSRAT) | Review integrasi endpoint menu dan unit test `pytest` | Tidak ada |
| 2026-12-06 | Heavenly| Membangun `order-service`, circuit breaker (`CLOSED`/`OPEN`/`HALF_OPEN`), fallback snapshot, dan publisher RabbitMQ | Integrasi autentikasi JWT dan format error RFC 9457 | Penyesuaian batas timeout total 2 detik per percobaan di `httpx` |
| 2026-12-06 | Chyntia | Menerapkan autentikasi JWT HS256, handler RFC 9457 (`errors.py`), dan consumer idempoten `notification-service` | Uji idempotensi consumer dan pembatasan akses peran (`mahasiswa` vs `admin`) | Validasi batas panjang password 72 byte pada `bcrypt` |
| 2026-12-07 | Stacy | Menyiapkan Docker Compose, Dockerfile non-root, logging JSON terstruktur, tracing OpenTelemetry ke Jaeger, CI, dan bukti demo | Finalisasi laporan evaluasi dan dokumentasi rilis akhir | Penyelarasan versi paket `opentelemetry-instrumentation-fastapi` |