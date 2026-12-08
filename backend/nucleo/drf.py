"""Django REST Framework con las mismas reglas que el resto de la API.

- Errores siempre como `{ "detalle": "..." }` (la interfaz lo muestra tal cual), también los de validación (422 con
  `campos`) y los `ErrorApi` que lancen las vistas.
- Sin sesión: 401 (DRF respondería 403 con autenticación por sesión).
- Una cuenta sin perfil no tiene acceso; el rol queda en `request.rol`, igual que con `requiere_sesion`.
"""
from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions, permissions
from rest_framework.response import Response

from cuentas.models import ADMIN
from cuentas.permisos import rol_de

from .http import ErrorApi

MENSAJES = {
    exceptions.NotAuthenticated: (401, 'Inicia sesión para continuar.'),
    exceptions.AuthenticationFailed: (401, 'Inicia sesión para continuar.'),
    exceptions.PermissionDenied: (403, 'No tienes permiso para esta acción.'),
    exceptions.NotFound: (404, 'No se encontró lo que buscas.'),
    exceptions.MethodNotAllowed: (405, 'Método no permitido.'),
    exceptions.UnsupportedMediaType: (415, 'Tipo de contenido no admitido.'),
    exceptions.ParseError: (400, 'La solicitud no es válida.'),
    exceptions.Throttled: (429, 'Demasiadas solicitudes. Espera un momento.'),
}


def _primer_texto(valor):
    if isinstance(valor, dict):
        for v in valor.values():
            return _primer_texto(v)
    if isinstance(valor, (list, tuple)) and valor:
        return _primer_texto(valor[0])
    return str(valor)


def manejar_error(exc, context):
    if isinstance(exc, ErrorApi):
        return Response({'detalle': exc.detalle, **exc.extra}, status=exc.status)
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()
    if isinstance(exc, exceptions.ValidationError):
        detalle = exc.detail if isinstance(exc.detail, dict) else {'no_field_errors': exc.detail}
        return Response({'detalle': _primer_texto(detalle), 'campos': sorted(detalle)}, status=422)
    if isinstance(exc, exceptions.APIException):
        status, texto = next(((s, t) for tipo, (s, t) in MENSAJES.items() if isinstance(exc, tipo)), (exc.status_code, None))
        if texto is None or (isinstance(exc, exceptions.PermissionDenied) and str(exc.detail) != exceptions.PermissionDenied.default_detail):
            texto = _primer_texto(exc.detail)
        respuesta = Response({'detalle': texto}, status=status)
        if isinstance(exc, exceptions.MethodNotAllowed) and context.get('view') is not None:
            respuesta['Allow'] = ', '.join(context['view'].allowed_methods)
        return respuesta
    return None     # otro error: lo atiende Django (500 en JSON con nucleo.http.error_interno)


class ConSesion(permissions.BasePermission):
    """Sesión iniciada y cuenta con perfil. Deja el rol en `request.rol`."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            raise exceptions.NotAuthenticated()
        rol = rol_de(request.user)
        if rol is None:
            raise exceptions.PermissionDenied('Tu cuenta no tiene un perfil asignado. Pide a la administración que lo configure.')
        request.rol = rol
        return True


def es_admin(request):
    return getattr(request, 'rol', None) == ADMIN


class SesionOpcional(permissions.BasePermission):
    """Para lo que también se ve sin sesión (las capas publicadas): deja `request.rol` si hay cuenta con perfil."""

    def has_permission(self, request, view):
        request.rol = rol_de(request.user) if request.user and request.user.is_authenticated else None
        return True
