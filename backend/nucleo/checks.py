from django.conf import settings
from django.core.checks import Warning, register


@register('nucleo', deploy=True)
def tareas_en_segundo_plano(app_configs, **kwargs):
    if not settings.REDIS_URL:
        return [Warning(
            'GEOPORTAL_REDIS_URL no está definida: las tareas en segundo plano corren dentro de la petición.',
            hint='En producción define GEOPORTAL_REDIS_URL (redis://...) y arranca un worker con `celery -A config worker`.',
            id='nucleo.W001',
        )]
    return []
