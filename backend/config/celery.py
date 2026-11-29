"""Aplicación Celery del servicio.

El worker se arranca con `celery -A config worker`. Lee la configuración `CELERY_*` de config/settings.py y descubre
las tareas en el módulo `tasks.py` de cada aplicación.
"""
import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('deltamap')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
