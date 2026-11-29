# Carga Celery junto con Django para que `@shared_task` use la configuración del servicio.
from .celery import app as celery_app

__all__ = ('celery_app',)
