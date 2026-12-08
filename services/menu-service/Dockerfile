# Ketiga service memakai Dockerfile yang sama.
# VERIFIKASI: pastikan tag di bawah ada di Docker Hub.
FROM python:3.12.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# User non-root. Folder /data (tempat SQLite) dibuat dan dimiliki user itu; named volume
# yang di-mount ke /data mewarisi kepemilikan ini saat pertama kali dibuat.
RUN groupadd --gid 10001 app \
 && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
 && mkdir /app /data \
 && chown app:app /app /data

WORKDIR /app

# Dependensi disalin lebih dulu supaya layer ini ter-cache selama requirements.txt tidak berubah.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=app:app app ./app

USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
