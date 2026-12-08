# Bukti

Berkas di folder ini dipakai untuk penilaian (observabilitas, deployment, dan ISO/IEC 25010).

| Berkas | Cara membuat | Otomatis? |
|---|---|---|
| `compose-ps.txt` | `bash scripts/collect_evidence.sh` | ya |
| `log-correlation-<id>.txt` | `bash scripts/collect_evidence.sh` | ya |
| `jaeger-trace-ringkasan.txt` | `bash scripts/collect_evidence.sh` | ya |
| `jaeger-trace.png` | buka URL pada ringkasan di atas, tangkap layar | manual |
| `demo-output.txt` | `bash scripts/demo.sh \| tee docs/bukti/demo-output.txt` | ya |
| `k6-summary.json` (bonus) | jalankan `loadtest/orders.js` (perintah ada di berkasnya) | ya |
| `video-cadangan.mp4` | rekam demo, kompres | manual |

## Tangkapan layar trace Jaeger

1. Jalankan `bash scripts/collect_evidence.sh`; skrip mencetak URL trace.
2. Buka URL itu, pastikan satu trace memuat span `order-service` dan `menu-service`.
3. Tangkap layar, simpan sebagai `docs/bukti/jaeger-trace.png`.

## Video cadangan (maksimal 5 menit, di bawah 50 MB)

Isi video: sistem dinyalakan dari kondisi bersih, alur pesanan, notifikasi, 401 dan 403, menu-service
dimatikan lalu dinyalakan, trace di Jaeger. Nilai demo dipotong separuh bila video dipakai, jadi ini
hanya cadangan bila demo langsung gagal.

1. Rekam layar (OBS Studio, Xbox Game Bar di Windows, atau perekam layar bawaan sistem).
2. Kompres dengan ffmpeg:

   ```bash
   ffmpeg -i rekaman.mp4 -vf scale=-2:720 -r 24 -c:v libx264 -crf 30 -preset slow -c:a aac -b:a 64k docs/bukti/video-cadangan.mp4
   ```

3. Periksa ukurannya (`ls -lh docs/bukti/video-cadangan.mp4`). Bila masih di atas 50 MB, naikkan `-crf` ke 33
   atau turunkan `scale` ke `-2:540`.
