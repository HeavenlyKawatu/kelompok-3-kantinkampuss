# Format dan Kode Error

Semua respons error di ketiga service (`menu-service`, `order-service`, `notification-service`)
memakai **RFC 9457 (Problem Details for HTTP APIs)**. Ini berlaku juga untuk error bawaan framework:
404 (rute tidak ada), 405 (metode salah), 422 (validasi), dan 500 (error tak terduga).

- `Content-Type: application/problem+json`
- Tidak ada stack trace di respons. Rincian error tak terduga hanya ada di log server.
- Setiap respons error membawa `correlation_id` (juga di header `X-Correlation-ID`). Sertakan
  nilai ini saat melaporkan masalah supaya log ketiga service mudah ditelusuri.

## Bentuk respons

Contoh error validasi (`POST /v1/auth/login` tanpa `password`):

```json
{
  "type": "https://kantinkampus.example/problems/validation-error",
  "title": "Data permintaan tidak valid",
  "status": 422,
  "detail": "Data permintaan tidak valid. Periksa daftar pada errors.",
  "instance": "/v1/auth/login",
  "code": "VALIDATION_ERROR",
  "correlation_id": "063bc8fd-068d-419c-94f3-51de629729e1",
  "errors": [
    { "field": "body.password", "message": "Field required", "type": "missing" }
  ]
}
```

| Field | Isi |
|---|---|
| `type` | `https://kantinkampus.example/problems/<kode-dalam-kebab-case>`; identitas jenis error |
| `title` | Judul singkat, tetap untuk satu kode |
| `status` | Sama dengan status HTTP respons |
| `detail` | Penjelasan untuk manusia, bahasa Indonesia |
| `instance` | Path permintaan yang menimbulkan error |
| `code` | Kode `UPPER_SNAKE_CASE` untuk dipakai program klien (lihat tabel di bawah) |
| `correlation_id` | ID penelusuran permintaan |
| `errors` | Hanya untuk `VALIDATION_ERROR`: daftar `field`, `message`, `type`. Nilai yang dikirim klien sengaja tidak diulang (bisa berisi password). |

Header yang kadang menyertai error: `WWW-Authenticate: Bearer` (401), `Allow` (405),
`Retry-After` (429 dan 503).

## Daftar kode

Klien sebaiknya mengambil keputusan dari `code`, bukan dari teks `detail`.

| Kode | Status | Kapan terjadi | Penanganan oleh klien |
|---|---|---|---|
| `AUTH_TOKEN_MISSING` | 401 | Endpoint yang butuh login dipanggil tanpa header `Authorization: Bearer <token>` (atau dengan skema lain, mis. Basic). | Login lewat `POST /v1/auth/login`, lalu kirim token pada setiap permintaan. |
| `AUTH_TOKEN_INVALID` | 401 | Token rusak, tanda tangan salah, penerbit (`iss`) salah, klaim wajib hilang, atau peran di token tidak dikenal. Penyebab sengaja tidak dirinci. | Buang token yang tersimpan dan login ulang. Jangan mengulang dengan token yang sama. |
| `AUTH_TOKEN_EXPIRED` | 401 | Token melewati waktu `exp` (berlaku 60 menit sejak login). | Login ulang untuk mendapat token baru. |
| `AUTH_INVALID_CREDENTIALS` | 401 | Login dengan username tak dikenal **atau** password salah. Keduanya sengaja tidak dibedakan. | Tampilkan "username atau password salah". Jangan mengulang otomatis. |
| `AUTH_FORBIDDEN_ROLE` | 403 | Token valid, tetapi peran (`mahasiswa` atau `admin`) tidak boleh memakai endpoint itu. | Jangan diulang. Sembunyikan fitur itu untuk peran tersebut. |
| `ORDER_ACCESS_DENIED` | 403 | Mahasiswa membuka pesanan milik orang lain (diterapkan order-service). | Jangan diulang. Pastikan ID pesanan milik pengguna yang sedang login. |
| `NOT_FOUND` | 404 | Rute tidak ada (error bawaan framework) atau sumber daya generik tidak ditemukan. | Periksa URL. |
| `MENU_NOT_FOUND` | 404 | `GET /v1/menus/{id}` pada menu-service dengan ID yang tidak ada. | Periksa ID menu, muat ulang daftar menu. |
| `ORDER_NOT_FOUND` | 404 | Pesanan dengan ID tersebut tidak ada. | Periksa ID pesanan. |
| `METHOD_NOT_ALLOWED` | 405 | Rute ada, tetapi metode HTTP-nya tidak didukung. | Lihat header `Allow` untuk metode yang diizinkan. |
| `MENU_UNAVAILABLE` | 409 | Pesanan memuat menu yang sedang tidak tersedia (`available = false`). | Minta pengguna memilih menu lain. |
| `INVALID_STATUS_TRANSITION` | 409 | Perubahan status pesanan menyalahi alur `PENDING→PREPARING→READY→COMPLETED` atau `PENDING/PREPARING→CANCELLED`. | Muat ulang status pesanan terbaru, lalu pilih transisi yang diizinkan. |
| `VALIDATION_ERROR` | 422 | Body, query, atau path tidak lolos validasi, termasuk JSON yang rusak. Rincian ada di `errors`. | Perbaiki field yang disebut di `errors`, lalu kirim ulang. |
| `RATE_LIMITED` | 429 | Terlalu banyak permintaan (hanya bila fitur bonus rate limit diaktifkan). | Tunggu sesuai header `Retry-After`. |
| `INTERNAL_ERROR` | 500 | Error tak terduga di server. Rinciannya hanya ada di log server. | Untuk `GET` boleh dicoba ulang sekali. Laporkan `correlation_id` bila berulang. |
| `MENU_SERVICE_UNAVAILABLE` | 503 | order-service tidak dapat menghubungi menu-service dan tidak ada snapshot menu yang masih berlaku. | Coba lagi setelah `Retry-After` detik. `GET /v1/orders` tetap berfungsi. |
| `HTTP_ERROR` | sesuai respons | Error HTTP lain dari framework yang tidak punya kode khusus (jarang). Status mengikuti status aslinya. | Tangani menurut `status`. Laporkan `correlation_id` bila berulang. |

## Menambah kode baru

1. Tambahkan ke `PROBLEMS` di `app/errors.py` (status, title, detail bawaan).
2. Salin `errors.py` yang sama ke ketiga service.
3. Tambahkan barisnya di tabel di atas, dengan kode ditulis `` `SEPERTI_INI` `` di kolom pertama.

`tests/test_consistency.py` di order-service gagal bila salinan `errors.py` berbeda, atau bila
daftar kode di tabel ini tidak persis sama dengan `PROBLEMS`.
