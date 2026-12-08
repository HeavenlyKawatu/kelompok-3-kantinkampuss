# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added

- Kontrak REST (OpenAPI 3.1) dan kontrak event (AsyncAPI 3.0) untuk Kantin Kampus UNSRAT.
- ADR 0001 (message broker), 0002 (autentikasi), dan 0003 (ketahanan).
- `menu-service`: `GET /health`, `GET /v1/menus`, dan `GET /v1/menus/{id}` dengan 12 menu Kantin Kampus UNSRAT (Ayam Goreng, Ayam Bakar, Ikan Bakar, minuman, dan camilan).
- `order-service`: login JWT (`admin`, `heavenly`, `risha`, `stacy`), pemesanan, circuit breaker, fallback snapshot, dan penerbitan event `order.created`.
- `notification-service`: consumer idempoten RabbitMQ dan endpoint admin `GET /v1/notifications`.
- Docker Compose, Dockerfile non-root, log JSON, tracing OpenTelemetry ke Jaeger, skrip demo, dan GitHub Actions CI.
