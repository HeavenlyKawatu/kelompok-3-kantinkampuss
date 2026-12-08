# ADR 0001: Pemilihan message broker

- Status: Diusulkan (ubah menjadi Diterima setelah direview kelompok)
- Tanggal: 2026-12-05

## Konteks

order-service harus memberi tahu notification-service bahwa pesanan dibuat, tanpa menunggu
notification-service. Syaratnya:

- Pengiriman asinkron. Bila notification-service mati sementara, pesan tetap menunggu.
- Semua komponen menyala dengan satu `docker compose up` di laptop.
- Aliran pesan mudah ditunjukkan saat demo.
- Dikerjakan 4 orang dalam sekitar 7 hari, dengan volume pesan skala kantin.

## Keputusan

Memakai **RabbitMQ** (image varian `-management`) dengan library `aio-pika`:

- exchange topic durable `kantin.events`, routing key `order.created`
- antrean durable `notification-service.order-created`, manual ack
- pesan persistent, dikirim dengan publisher confirm

## Alternatif

| Pilihan | Kelebihan | Mengapa tidak dipilih |
|---|---|---|
| Panggilan REST dari order-service ke notification-service | Tanpa komponen tambahan | Pesanan ikut terganggu saat notification-service mati, atau notifikasinya hilang |
| Apache Kafka | Log tersimpan, bisa diputar ulang, throughput sangat tinggi | Partisi, offset, dan consumer group menambah materi; replay tidak kita butuhkan |
| Redis Streams | Ringan, punya consumer group dan `XACK` | Daya tahan data bergantung setelan persistence; routing per topik diatur sendiri |
| NATS | Sangat ringan dan cepat | NATS inti tidak menyimpan pesan; perlu JetStream yang harus dipelajari tambahan |

## Konsekuensi

Baik:

- order-service tetap menerima pesanan saat notification-service mati.
- Antrean bisa diperlihatkan lewat management UI (port 15672).
- Consumer baru cukup membuat antreannya sendiri, tanpa mengubah order-service.

Buruk atau perlu dijaga:

- Ada satu komponen lagi yang harus sehat (perlu healthcheck dan `depends_on`).
- Event diterbitkan setelah commit database tanpa outbox. Bila broker mati saat itu, pesanan
  tersimpan tetapi event-nya hilang. Diterima untuk lingkup wajib; outbox adalah bonus.
- Manual ack berarti pesan bisa terkirim lebih dari sekali, jadi consumer harus mengabaikan
  `event_id` yang sudah disimpan.
- Pesan yang terbit sebelum antrean dan binding dibuat tidak akan masuk antrean.
  notification-service mendeklarasikannya saat start, dan sebaiknya baru dianggap sehat setelah
  itu.
- Belum ada dead letter queue (bonus). Pesan rusak harus ditolak dengan `requeue=False` dan
  dicatat di log, supaya tidak berputar tanpa henti.
