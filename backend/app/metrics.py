"""Angka untuk Prometheus: berapa permintaan, berapa lama dijawab, dan berapa yang gagal.

Dibaca di /metrics, yang hanya bisa dibuka dari dalam cluster. nginx hanya meneruskan /api/.
"""

import time

from fastapi import Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest

# Histogram juga menghitung jumlah permintaan, jadi tidak perlu penghitung terpisah.
REQUESTS = Histogram(
    "http_request_duration_seconds",
    "Lama menjawab permintaan",
    ["method", "route", "status"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
# Pemeriksaan rutin dari Kubernetes bukan permintaan pengguna.
SKIPPED = {"/api/health", "/api/ready", "/metrics"}


async def measure(request: Request, call_next):
    if request.url.path in SKIPPED:
        return await call_next(request)
    start = time.perf_counter()
    status = 500  # kalau call_next melempar error
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # Pola alamatnya, misalnya /branches/{branch_id}/classes, supaya ID tidak ikut tercatat.
        route = getattr(request.scope.get("route"), "path", "lainnya")
        REQUESTS.labels(request.method, route, status).observe(time.perf_counter() - start)


def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
