"""Celery application. Workers: ``celery -A config worker -l info``; scheduler: ``celery -A config beat -l info``."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("fyndbiz360")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
