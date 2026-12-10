"""Gunicorn settings for the API container. Gunicorn loads ./gunicorn.conf.py automatically.
Every value can be overridden from the environment without rebuilding the image."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "3"))
threads = int(os.environ.get("GUNICORN_THREADS", "2"))
worker_class = "gthread"
# Report exports and PDF generation can take a while; anything slower belongs in Celery.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5
# Recycle workers now and then so a slow leak cannot grow without bound.
max_requests = int(os.environ.get("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = 100
# Only our own proxy (Caddy or Next.js on the private Docker network) reaches this port.
forwarded_allow_ips = "*"
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
# Keep temporary upload files in memory-backed storage when available.
worker_tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None
