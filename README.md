# KantinKampus (Kantin Kampus UNSRAT)

Sistem pemesanan makanan untuk **Kantin Kampus UNSRAT** berbasis tiga microservice yang saling terintegrasi. Tugas akhir mata kuliah Aplikasi Berorientasi Service (TIK3181).

## Anggota

| Nama | NIM | Peran |
|---|---|---|
| Riskha | 240211060120 | Koordinator, arsitek, dokumentasi dan QA; `menu-service` |
| Heavenly | 240211060018 | Backend dan integrasi: `order-service`, event |
| Chyntia | 240211060027 | Keamanan: login, format error RFC 9457, `notification-service` |
| Stacy | 240211060016 | DevOps dan observabilitas |

## Arsitektur

```mermaid
flowchart LR
    klien([Klien])
    subgraph compose[Docker Compose]
        order["order-service :8002<br/>+ SQLite"]
        menu["menu-service :8001<br/>+ SQLite"]
        mq[("RabbitMQ<br/>kantin.events")]
        notif["notification-service :8003<br/>+ SQLite"]
        jaeger["Jaeger :16686"]
    end
    klien -->|REST: login, pesanan| order
    order -->|REST: cek menu| menu
    order -.->|publish order.created| mq
    mq -.->|consume| notif
    klien -->|REST: notifikasi, admin| notif
    order & menu & notif -.->|trace OTLP| jaeger
```

## Menjalankan Seluruh Sistem (Docker Compose)

```bash
cp .env.example .env
docker compose up -d --build --wait
bash scripts/demo.sh
```

Alamat utama di host:
- `menu-service`: <http://localhost:8001/v1/menus>
- `order-service`: <http://localhost:8002/health>
- `notification-service`: <http://localhost:8003/health>
- RabbitMQ Management UI: <http://localhost:15672>
- Jaeger UI: <http://localhost:16686>

## Contoh Menu Kantin Kampus UNSRAT

Saat pertama kali menyala, `menu-service` mengisi 12 menu kantin (harga dalam rupiah):
`Ayam Goreng`, `Ayam Bakar`, `Ikan Bakar`, `Ayam Rica-Rica` (sengaja tidak tersedia untuk uji `409`), `Nasi Goreng Kampus`, `Mie Goreng`, `Tinutuan (Bubur Manado)`, `Pisang Goroho Goreng`, `Tahu Isi`, `Es Teh Manis`, `Es Jeruk`, dan `Air Mineral`.

## Akun Uji

Password diambil dari berkas `.env` (salin dari [`.env.example`](.env.example)), tidak pernah ditulis di kode.

| Nama | Peran | Username | Password |
|---|---|---|---|
| Admin Kantin UNSRAT | `admin` | `admin` | nilai `SEED_ADMIN_PASSWORD` |
| Heavenly Kawatu | `mahasiswa` | `heavenly` | nilai `SEED_STUDENT_PASSWORD` |
| Risha Chyntia | `mahasiswa` | `risha` | nilai `SEED_STUDENT_PASSWORD` |
| Stacy | `mahasiswa` | `stacy` | nilai `SEED_STUDENT_PASSWORD` |

## Dokumen

- [Kontrak REST (OpenAPI)](docs/api/openapi.yaml)
- [Kontrak event (AsyncAPI)](docs/api/asyncapi.yaml)
- [Katalog kode error (RFC 9457)](docs/errors.md)
- [ADR 0001: message broker](docs/adr/0001-pemilihan-message-broker.md)
- [ADR 0002: autentikasi](docs/adr/0002-strategi-autentikasi.md)
- [ADR 0003: ketahanan](docs/adr/0003-ketahanan-panggilan-menu.md)
- [Konteks proyek dan catatan antar-anggota](docs/konteks-proyek.md)
- [Catatan standup](docs/catatan-standup.md)
- [Penggunaan AI](docs/penggunaan-ai.md)
- [Cara berkontribusi](CONTRIBUTING.md)
- [Riwayat perubahan](CHANGELOG.md)

Menyusul (dilengkapi kelompok): `docs/quickstart.md`, `docs/evaluasi.md`, dan `docs/slide.pdf`.
