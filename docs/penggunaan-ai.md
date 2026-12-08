# Catatan penggunaan AI

Setiap pemakaian AI yang hasilnya masuk repo dicatat di sini. Pengomit wajib memahami dan bisa
menjelaskan hasilnya. Catat juga sesi AI yang dipakai untuk menyusun rencana dan prompt.

| Tanggal | Anggota | Alat | Bagian | Ringkasan prompt | Apa yang diubah dari hasil AI |
|---|---|---|---|---|---|
| 2026-12-04 s.d. 2026-12-05 | Anggota 1 (Riskha) | Claude | Kontrak OpenAPI dan AsyncAPI, kerangka repo, ADR 0001-0003, `menu-service` dan unit test-nya | Prompt 0 lalu Prompt 1 tahap 1 dan 2 untuk kontrak layanan, ADR, dan implementasi `menu-service` | Verifikasi skema rute OpenAPI dengan aplikasi FastAPI, penyesuaian seed 12 menu Kantin Kampus UNSRAT, dan pengecekan ulang seluruh test `pytest` |
| 2026-12-05 | Anggota 2 (Heavenly) | Claude (Claude Code) | `order-service`: circuit breaker, `MenuClient`, snapshot fallback, event publisher, endpoint pesanan | Konteks proyek KantinKampus, kerjakan bagian Anggota 2 | Penyelarasan dengan modul `security.py` dan `errors.py` Anggota 3 serta middleware observabilitas Anggota 4 saat integrasi |
| 2026-12-06 | Anggota 3 (Chyntia) | Claude | Keamanan JWT HS256, katalog error RFC 9457 (`docs/errors.md`), dan `notification-service` | Implementasi autentikasi peran, handler Problem Details, dan consumer RabbitMQ idempoten | Penyesuaian validasi batas 72 byte password `bcrypt` dan penyamaan klaim `sub` bertipe string |
| 2026-12-06 | Anggota 4 (Stacy) | Claude | `compose.yaml`, Dockerfile non-root, modul `observability`, skrip demo, dan GitHub Actions CI | Setup Docker Compose, log JSON, OpenTelemetry OTLP ke Jaeger, serta skrip verifikasi end-to-end | Penyesuaian versi dependensi OpenTelemetry agar kompatibel dengan FastAPI serta pengambilan bukti log dan trace dari laptop |
| 2026-12-07 | Integrasi Kelompok | Antigravity | Penggabungan 4 anggota, humanize komentar/kode bahasa Indonesia, penyesuaian menu Kantin Kampus UNSRAT & akun mahasiswa (Heavenly Kawatu, Risha Chyntia, Stacy) | Audit 4 folder, gabung sesuai kepemilikan, humanize kode berbahasa Indonesia, pasang tema Kantin Kampus UNSRAT, verifikasi penuh | Penyelarasan antar modul, penambahan data UNSRAT, dan pengujian ulang menyeluruh |