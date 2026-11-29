"""Cliente mínimo de clamd (ClamAV) por TCP con el protocolo INSTREAM.

El archivo se manda por trozos al demonio, que responde `stream: OK` o `stream: <firma> FOUND`. clamd debe aceptar
trozos del tamaño máximo de un archivo (`StreamMaxLength` en clamd.conf, ver backend/docker/clamd.conf).
"""
import socket
import struct

from django.conf import settings

TROZO = 64 * 1024
LIMPIO = 'limpio'
SIN_ESCANEAR = 'sin escanear'


class AntivirusNoDisponible(Exception):
    """clamd no respondió o respondió con un error: la tarea se reintenta."""


def activo():
    return bool(settings.CLAMAV_HOST)


def _conectar():
    try:
        return socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=settings.CLAMAV_TIMEOUT_S)
    except OSError as e:
        raise AntivirusNoDisponible(f'No se pudo conectar con ClamAV ({e}).')


def _respuesta(conexion):
    datos = b''
    while not datos.endswith(bytes([0])):
        trozo = conexion.recv(4096)
        if not trozo:
            break
        datos += trozo
    return datos.rstrip(bytes([0])).decode('utf-8', 'replace').strip()


def ping():
    with _conectar() as c:
        c.sendall(b'zPING' + bytes([0]))
        return _respuesta(c) == 'PONG'


def escanear(ruta):
    """`None` si está limpio; el nombre de la firma si ClamAV encontró algo."""
    with _conectar() as c, open(ruta, 'rb') as f:
        try:
            c.sendall(b'zINSTREAM' + bytes([0]))
            while True:
                trozo = f.read(TROZO)
                if not trozo:
                    break
                c.sendall(struct.pack('>I', len(trozo)) + trozo)
            c.sendall(struct.pack('>I', 0))
            texto = _respuesta(c)
        except OSError as e:
            raise AntivirusNoDisponible(f'ClamAV cortó la conexión ({e}).')
    if texto.endswith('OK'):
        return None
    if texto.endswith('FOUND'):
        return texto.split(':', 1)[-1].rsplit(' ', 1)[0].strip() or 'firma desconocida'
    raise AntivirusNoDisponible(f'ClamAV respondió: {texto[:200] or "nada"}')
