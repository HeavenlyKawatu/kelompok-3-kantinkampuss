# Cara berkontribusi

## Alur kerja

1. Ambil `main` terbaru: `git switch main` lalu `git pull`.
2. Satu fitur satu branch, misalnya `git switch -c feat/order-create`.
3. Commit kecil-kecil, lalu push dan buka Pull Request ke `main`.
4. Minimal 1 anggota **lain** mereview dan menyetujui.
5. Merge setelah CI hijau, dengan "Create a merge commit" supaya commit tiap orang tetap
   terlihat (squash menggabungkannya menjadi satu).

## Nama branch

`feat/...`, `fix/...`, `docs/...`, `test/...`, `ci/...`, `chore/...`

## Pesan commit (Conventional Commits, bahasa Inggris)

Bentuknya `<type>(<scope>): <summary>`, contohnya:

- `feat(menu): add list and detail endpoints`
- `docs(adr): record message broker decision`
- `fix(order): reject invalid status transition`

Type: `feat`, `fix`, `docs`, `test`, `refactor`, `ci`, `chore`.
Scope: `menu`, `order`, `notification`, `contract`, `adr`, `repo`.

## Review

Reviewer membaca perubahannya, menjalankan bila bisa, dan bertanya bila ada baris yang tidak
jelas. Tulis komentar yang spesifik, bukan hanya "LGTM".

## Akun

Tiap anggota commit dengan akunnya sendiri. Cek `git config user.email`: alamatnya harus
terdaftar di akun GitHub kalian, kalau tidak commit tidak terhitung sebagai milik kalian.

## Proteksi `main`

Di pengaturan repo, buat aturan untuk `main`: wajib Pull Request, 1 persetujuan, dan CI lulus.
Menurut [dokumentasi GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches),
fitur ini gratis untuk repo publik; repo privat memerlukan GitHub Pro atau Team.

## Mengubah kontrak

`docs/api/openapi.yaml` dan `docs/api/asyncapi.yaml` dipakai bersama. Usulkan perubahannya lewat
PR dan minta review dari anggota yang terdampak sebelum mengubah kode.

## Penggunaan AI

Catat di [`docs/penggunaan-ai.md`](docs/penggunaan-ai.md). Jangan commit baris yang belum bisa
kalian jelaskan.
