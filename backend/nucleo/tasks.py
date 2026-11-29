"""Tareas de infraestructura. Las de cargas (fase D) vivirán en su propia aplicación."""
from celery import shared_task


@shared_task(name='nucleo.ping')
def ping():
    """Comprueba que un worker recibe y ejecuta tareas: `celery -A config call nucleo.ping`."""
    return 'pong'
