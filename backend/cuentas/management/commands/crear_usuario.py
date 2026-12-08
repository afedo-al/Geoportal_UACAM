"""Crea una cuenta con su rol. La contraseña se pide por teclado, se lee de la entrada estándar o se genera al azar;
nunca se pasa como argumento."""
import getpass
import os
import secrets
import sys
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cuentas.models import ADMIN, INVESTIGADOR, Perfil

# Sin caracteres ambiguos (0/O, 1/l/I): 4 grupos de 5 dan unos 113 bits de entropía
ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'


def generar_contrasena():
    return '-'.join(''.join(secrets.choice(ALFABETO) for _ in range(5)) for _ in range(4))


class Command(BaseCommand):
    help = 'Crea una cuenta de administración o de investigación.'

    def add_arguments(self, parser):
        parser.add_argument('usuario')
        parser.add_argument('--rol', choices=[ADMIN, INVESTIGADOR], default=INVESTIGADOR)
        parser.add_argument('--correo', default='')
        parser.add_argument('--nombre', default='')
        parser.add_argument('--cargo', default='')
        origen = parser.add_mutually_exclusive_group()
        origen.add_argument('--password-stdin', action='store_true', help='Lee la contraseña de la entrada estándar (para automatizar).')
        origen.add_argument('--generar', action='store_true', help='Genera una contraseña aleatoria fuerte y la muestra una sola vez.')
        parser.add_argument('--salida', default='', help='Con --generar, escribe la contraseña en este archivo (permisos 0600) en vez de mostrarla.')

    def handle(self, *args, **opciones):
        Usuario = get_user_model()
        nombre_usuario = opciones['usuario'].strip()
        if not nombre_usuario:
            raise CommandError('El usuario no puede estar vacío.')
        if Usuario.objects.filter(username__iexact=nombre_usuario).exists():
            raise CommandError(f'Ya existe una cuenta «{nombre_usuario}».')
        correo = opciones['correo'].strip()
        if correo and Usuario.objects.filter(email__iexact=correo).exists():
            raise CommandError('Ya existe una cuenta con ese correo.')

        if opciones['salida'] and not opciones['generar']:
            raise CommandError('--salida solo se usa junto con --generar.')
        salida = Path(opciones['salida']) if opciones['salida'] else None
        if salida and salida.exists():
            raise CommandError(f'El archivo {salida} ya existe; no se sobrescribe.')

        if opciones['generar']:
            contrasena = generar_contrasena()
        elif opciones['password_stdin']:
            contrasena = sys.stdin.readline().rstrip('\r\n')
        else:
            contrasena = getpass.getpass('Contraseña: ')
            if contrasena != getpass.getpass('Repite la contraseña: '):
                raise CommandError('Las contraseñas no coinciden.')
        usuario = Usuario(username=nombre_usuario, email=correo, first_name=opciones['nombre'].strip()[:150])
        try:
            validate_password(contrasena, usuario)
        except ValidationError as e:
            raise CommandError('Contraseña no válida: ' + ' '.join(e.messages))

        with transaction.atomic():
            usuario.set_password(contrasena)
            usuario.save()
            Perfil.objects.create(usuario=usuario, rol=opciones['rol'], cargo=opciones['cargo'].strip())
        self.stdout.write(self.style.SUCCESS(f'Cuenta «{nombre_usuario}» creada con rol {opciones["rol"]}.'))
        if not opciones['generar']:
            return
        aviso = (f'Usuario:    {nombre_usuario}' + (f'  (o {correo})' if correo else '') + f'\nContraseña: {contrasena}\n\n'
                 'Guárdala en un gestor de contraseñas: no se puede recuperar, solo cambiar.\n')
        if salida:
            fd = os.open(salida, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(aviso + 'Borra este archivo cuando la hayas guardado.\n')
            self.stdout.write(f'La contraseña quedó en {salida}.')
        else:
            self.stdout.write(aviso)
