# Catatan penggunaan AI

Setiap pemakaian AI yang hasilnya masuk repo dicatat di sini. Pengomit wajib memahami dan bisa
menjelaskan hasilnya. Catat juga sesi AI yang dipakai untuk menyusun rencana dan prompt.

| Tanggal | Anggota | Alat | Bagian | Ringkasan prompt | Apa yang diubah dari hasil AI |
|---|---|---|---|---|---|
| 2026-12-04 s.d. 2026-12-05 | Anggota 1 (Riskha) | Claude | Kontrak OpenAPI & AsyncAPI, struktur awal repo, ADR 0001-0003, `menu-service` dan unit test | Minta dibuatkan kerangka awal proyek, kontrak API, dokumen keputusan arsitektur (ADR), serta kode `menu-service` beserta test-nya | Mengecek kecocokan endpoint di OpenAPI dengan kode FastAPI, mengganti daftar menu jadi 12 menu Kantin Kampus UNSRAT, dan memastikan semua `pytest` lulus |
| 2026-12-05 | Anggota 2 (Heavenly) | Claude (Claude Code) | `order-service` (circuit breaker, `MenuClient`, fallback snapshot, event publisher, endpoint pesanan) | Membuat service pemesanan yang memanggil `menu-service` dengan retry, circuit breaker, cache snapshot, dan kirim event ke RabbitMQ | Menyesuaikan pemakaian token JWT dan format error dari bagian Anggota 3 serta menambahkan logging dan tracing dari Anggota 4 |
| 2026-12-06 | Anggota 3 (Chyntia) | Claude | Login JWT HS256, format error RFC 9457 (`docs/errors.md`), dan `notification-service` | Membuat sistem login JWT, format respons error seragam pakai Problem Details, dan consumer RabbitMQ di `notification-service` | Menambah cek batas panjang password 72 byte untuk `bcrypt` agar tidak error 500 dan mengubah klaim `sub` JWT jadi string |
| 2026-12-06 | Anggota 4 (Stacy) | Claude | `compose.yaml`, Dockerfile, logging JSON, tracing Jaeger, skrip demo, dan GitHub Actions CI | Menyiapkan konfigurasi Docker Compose untuk semua service, log JSON, tracing ke Jaeger, skrip demo otomatis, dan workflow CI | Menyamakan versi library OpenTelemetry agar tidak bentrok dengan FastAPI serta mengambil bukti trace dan log langsung dari laptop |

