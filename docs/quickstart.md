# Panduan Quickstart KantinKampus (UNSRAT)

Panduan singkat menjalankan seluruh microservice **KantinKampus (Kantin Kampus UNSRAT)** secara lokal menggunakan Docker Compose.

## 1. Prasyarat

- Docker Desktop / Docker Engine beserta Docker Compose v2
- Git dan terminal Bash (Git Bash / UCRT64 / Linux / macOS)
- Port kosong pada host: `8001`, `8002`, `8003`, `15672`, dan `16686`

## 2. Konfigurasi Environment dan Menjalankan Layanan

1. Salin berkas contoh environment menjadi `.env`:
   ```bash
   cp .env.example .env
   ```
2. Bangun image dan jalankan seluruh container hingga berstatus `healthy`:
   ```bash
   docker compose up -d --build --wait
   ```
3. Periksa status seluruh container:
   ```bash
   docker compose ps
   ```

## 3. Daftar Alamat Layanan dan UI

| Layanan / UI | Alamat Host | Keterangan |
|---|---|---|
| `menu-service` | `http://localhost:8001/v1/menus` | Katalog 12 menu Kantin Kampus UNSRAT |
| `order-service` | `http://localhost:8002/health` | Autentikasi JWT, pemesanan, circuit breaker |
| `notification-service` | `http://localhost:8003/health` | Consumer event RabbitMQ dan riwayat notifikasi |
| RabbitMQ Management | `http://localhost:15672` | UI broker pesan (kredensial sesuai `.env`) |
| Jaeger UI | `http://localhost:16686` | Distributed tracing OpenTelemetry |

## 4. Akun Uji Bawaan

Password akun uji diambil dari `SEED_ADMIN_PASSWORD` dan `SEED_STUDENT_PASSWORD` di berkas `.env`:

- **Admin:** username `admin` (peran `admin`)
- **Mahasiswa:** username `heavenly`, `risha`, atau `stacy` (peran `mahasiswa`)

## 5. Menjalankan Pengujian Otomatis & Demo End-to-End

1. Jalankan skrip demo untuk menguji seluruh alur login, pembuatan pesanan, event RabbitMQ, validasi error RFC 9457, dan pemulihan circuit breaker:
   ```bash
   bash scripts/demo.sh
   ```
2. Jalankan linter dan unit test per service:
   ```bash
   ruff check .
   pytest services/menu-service
   pytest services/order-service
   pytest services/notification-service
   ```

## 6. Menghentikan Sistem

```bash
docker compose down
```
*(Tambahkan flag `-v` menjadi `docker compose down -v` apabila ingin menghapus volume database SQLite dan antrean RabbitMQ.)*