"""Vuelve a pedir la revisión automática de las cargas que siguen en «recibida».

Útil si Redis o el worker estuvieron caídos al subirlas. Es seguro repetirlo: la tarea solo actúa sobre cargas
«recibida», así que una carga ya revisada no se vuelve a procesar.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from cargas.models import RECIBIDA, Carga
from cargas.views import encolar


class Command(BaseCommand):
    help = 'Vuelve a encolar la revisión de las cargas que siguen en «recibida».'

    def add_arguments(self, parser):
        parser.add_argument('--minutos', type=int, default=5,
                            help='Solo las recibidas hace al menos estos minutos (para no duplicar las que están en curso).')

    def handle(self, *args, **opciones):
        limite = timezone.now() - timedelta(minutes=max(0, opciones['minutos']))
        pendientes = list(Carga.objects.filter(estado=RECIBIDA, creada__lte=limite).values_list('id', flat=True))
        encoladas = sum(1 for carga_id in pendientes if encolar(carga_id))
        self.stdout.write(f'{encoladas} de {len(pendientes)} cargas encoladas.')
