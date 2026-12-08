# ADR 0002: Strategi autentikasi

- Status: Diusulkan (ubah menjadi Diterima setelah direview kelompok)
- Tanggal: 2026-12-05

## Konteks

- Ada dua peran, `mahasiswa` dan `admin`. Endpoint pengubah data wajib bertoken.
- Login hanya ada di order-service, tetapi notification-service juga harus memeriksa token.
- Lingkupnya tugas kuliah: tidak ada identity provider terpisah.

## Keputusan

- Token **JWT HS256**, ditandatangani dengan `JWT_SECRET` (minimal 32 byte) dari environment.
- Klaim: `sub` (id pengguna sebagai **string**), `username`, `role`, `iat`, `exp` (60 menit),
  `iss` (`JWT_ISSUER`).
- Verifikasi mengunci algoritme (`algorithms=["HS256"]`) serta memeriksa `exp` dan `iss`.
- Password disimpan sebagai hash bcrypt.
- Service yang memeriksa token memiliki salinan `security.py` yang identik.
- `JWT_SECRET` hanya diberikan ke order-service dan notification-service. menu-service hanya
  punya endpoint baca yang publik, jadi tidak memerlukannya.

## Alternatif

| Pilihan | Kelebihan | Mengapa tidak dipilih |
|---|---|---|
| JWT RS256 | Hanya penerbit yang bisa membuat token; service lain cukup kunci publik | Pasangan kunci harus dibuat dan dibagikan, menambah langkah quickstart |
| Sesi di server | Token bisa dicabut seketika | Tiap permintaan butuh penyimpanan sesi bersama atau panggilan ke order-service |
| Identity provider (misalnya Keycloak) | Fitur lengkap | Satu komponen besar tambahan, di luar lingkup |
| Paket bersama untuk `security.py` | Satu sumber kode | Build tiap service bergantung folder luar dan harus dirilis bersamaan; terlalu mahal untuk kode sekecil ini |

## Konsekuensi

Baik:

- Verifikasi tanpa panggilan jaringan. notification-service tetap bisa memeriksa token yang
  sudah terbit walau order-service mati.

Buruk atau perlu dijaga:

- HS256 simetris: siapa pun yang memegang `JWT_SECRET` bisa membuat token admin. Karena itu
  secret hanya dibagikan ke dua service dan tidak pernah dicatat di log.
- Token tidak bisa dicabut sebelum kedaluwarsa. Mengganti `JWT_SECRET` membatalkan semua token.
- Dua salinan `security.py` bisa berbeda tanpa disadari. Bandingkan isinya di CI.
- Bila kelak ada service milik tim lain, pindah ke RS256.
