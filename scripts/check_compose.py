"""Pemeriksaan statis compose.yaml tanpa Docker.

Jalankan dari root repo:  python scripts/check_compose.py

Melengkapi `docker compose config -q` dengan aturan proyek: versi image dipin, port yang
dipublikasikan dibatasi, healthcheck ada, secret tidak ditulis langsung, dan semua
variabel ${...} terdaftar di .env.example. Keluar dengan kode 1 bila ada pelanggaran.
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
APP_SERVICES = ["menu-service", "order-service", "notification-service"]
ALLOWED_HOST_PORTS = {8001, 8002, 8003, 15672, 16686}
SECRET_WORDS = ("SECRET", "PASS", "TOKEN", "KEY")

errors: list[str] = []


def check(ok: bool, message: str) -> None:
    if not ok:
        errors.append(message)


def has_pinned_tag(image: str) -> bool:
    """True bila image punya tag selain latest, mis. rabbitmq:3.13.7-management."""
    name = image.split("/")[-1]
    return ":" in name and not name.endswith(":latest")


def env_of(svc: dict) -> dict:
    env = svc.get("environment") or {}
    if isinstance(env, list):  # bentuk "KEY=VALUE"
        return dict(item.split("=", 1) for item in env if "=" in item)
    return env


def depends_on_of(svc: dict) -> dict:
    deps = svc.get("depends_on") or {}
    return {name: {} for name in deps} if isinstance(deps, list) else deps


compose_text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
compose = yaml.safe_load(compose_text)
services = compose.get("services", {})
declared_volumes = compose.get("volumes") or {}

check("version" not in compose, "compose.yaml tidak boleh memakai key 'version'")

for name, svc in services.items():
    if "image" in svc:
        check(has_pinned_tag(svc["image"]), f"{name}: image '{svc['image']}' harus dipin, bukan latest")
    check(svc.get("restart") == "unless-stopped", f"{name}: restart harus 'unless-stopped'")
    for port in svc.get("ports", []):
        parts = str(port).split(":")
        host_port = int(parts[-2]) if len(parts) >= 2 else None
        check(host_port in ALLOWED_HOST_PORTS, f"{name}: port host '{port}' tidak diizinkan")
    for key, value in env_of(svc).items():
        if any(word in key.upper() for word in SECRET_WORDS):
            check(str(value).startswith("${"), f"{name}: {key} harus dari .env, bukan nilai tetap")
    for volume in svc.get("volumes", []):
        source = str(volume).split(":")[0]
        check(source in declared_volumes, f"{name}: volume '{source}' belum dideklarasikan")

for name in APP_SERVICES:
    svc = services.get(name)
    check(svc is not None, f"service '{name}' tidak ada di compose.yaml")
    if svc is None:
        continue
    check("build" in svc, f"{name}: harus punya 'build'")
    check("healthcheck" in svc, f"{name}: healthcheck belum ada")

for name in ("order-service", "notification-service"):
    rabbit = depends_on_of(services.get(name) or {}).get("rabbitmq") or {}
    check(rabbit.get("condition") == "service_healthy", f"{name}: depends_on rabbitmq harus service_healthy")

# Ketahanan: order-service harus bisa start walau menu-service mati.
order_deps = depends_on_of(services.get("order-service") or {})
check("menu-service" not in order_deps, "order-service tidak boleh menunggu menu-service")

# Semua variabel ${NAMA} tanpa nilai bawaan wajib terdaftar di .env.example.
env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
defined = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", env_example, flags=re.MULTILINE))
for match in re.finditer(r"\$\{([A-Z][A-Z0-9_]*)([^}]*)\}", compose_text):
    var, modifier = match.groups()
    if not modifier.startswith(":-"):
        check(var in defined, f"variabel {var} dipakai compose.yaml tetapi tidak ada di .env.example")

for dockerfile in sorted(ROOT.glob("services/*/Dockerfile")):
    for line in dockerfile.read_text(encoding="utf-8").splitlines():
        if line.strip().upper().startswith("FROM "):
            image = line.split()[1]
            check(has_pinned_tag(image), f"{dockerfile.parent.name}: FROM {image} harus dipin, bukan latest")

gitignore = ROOT / ".gitignore"
if gitignore.exists():
    lines = [line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()]
    check(".env" in lines, ".gitignore harus memuat baris '.env'")

if errors:
    print("Pemeriksaan compose GAGAL:")
    for message in errors:
        print(f" - {message}")
    sys.exit(1)
print("Pemeriksaan compose OK")
