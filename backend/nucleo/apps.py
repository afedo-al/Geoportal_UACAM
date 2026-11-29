from django.apps import AppConfig


class NucleoConfig(AppConfig):
    name = 'nucleo'
    verbose_name = 'Núcleo'

    def ready(self):
        from . import checks  # noqa: F401  registra los chequeos del sistema
