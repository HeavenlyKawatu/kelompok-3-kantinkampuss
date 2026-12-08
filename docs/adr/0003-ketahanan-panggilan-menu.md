# ADR 0003: Ketahanan panggilan order-service ke menu-service

- Status: Diusulkan (ubah menjadi Diterima setelah direview kelompok)
- Tanggal: 2026-12-05

## Konteks

`POST /v1/orders` membutuhkan harga dan ketersediaan dari menu-service. Karena panggilannya
sinkron, gangguan di menu-service bisa merambat ke order-service.

## Keputusan

- Timeout per percobaan: connect 1 detik, total 2 detik.
- Retry maksimal 3 percobaan dengan backoff eksponensial dan jitter. Hanya untuk GET, dan hanya
  untuk error koneksi, timeout, 502, 503, atau 504.
- Circuit breaker buatan sendiri: terbuka setelah 3 panggilan gagal beruntun (dihitung setelah
  retry habis), lalu `HALF_OPEN` setelah 15 detik.
- Fallback: snapshot menu berumur maksimal 10 menit, dan pesanan ditandai
  `menu_validation = "cache"`. Tanpa snapshot, jawab 503 `MENU_SERVICE_UNAVAILABLE` dengan
  `Retry-After`.
- `/health` order-service tetap 200 dan menampilkan status breaker.

## Alternatif

| Pilihan | Kelebihan | Mengapa tidak dipilih |
|---|---|---|
| Tanpa fallback, langsung 503 | Paling sederhana | Pemesanan berhenti setiap menu-service mati |
| Menyalin data menu lewat event | order-service tidak perlu memanggil menu-service | Perlu event dan consumer tambahan, di luar lingkup |
| Library breaker/retry | Kode lebih sedikit | Spesifikasi meminta breaker sendiri yang diuji tiap transisinya |

## Konsekuensi

- Harga dari snapshot bisa tertinggal sampai 10 menit.
- Sebelum breaker terbuka, satu permintaan bisa menunggu 3 percobaan (lebih dari 6 detik bila
  semuanya timeout). Setelah terbuka, langsung ke fallback.
- Status breaker disimpan di memori: restart mengembalikannya ke `CLOSED`. Cukup untuk satu
  instance.
- Masih harus diputuskan pemilik order-service: bila snapshot diisi per menu
  (`GET /v1/menus/{id}`), fallback hanya melayani menu yang pernah dipesan dalam 10 menit
  terakhir. Mengambil `GET /v1/menus` mengisi semua menu sekaligus, tetapi harus disesuaikan
  bila pagination ditambahkan.
