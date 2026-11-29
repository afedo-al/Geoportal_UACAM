import os
import subprocess
import sys
import tempfile
from pathlib import Path

import unittest

from django.conf import settings
from django.test import Client, SimpleTestCase, TestCase

from nucleo.bitacora import registrar
from nucleo.models import RegistroBitacora
from nucleo.pruebas import ClienteApi

BACKEND = Path(__file__).resolve().parent.parent


class SaludYErroresTest(TestCase):
    def test_salud_responde_ok(self):
        r = Client().get('/api/salud')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'estado': 'ok'})

    def test_metodo_no_permitido_es_json(self):
        r = ClienteApi().post('/api/salud')
        self.assertEqual(r.status_code, 405)
        self.assertIn('detalle', r.json())
        self.assertEqual(r['Allow'], 'GET')

    def test_ruta_inexistente_responde_json(self):
        r = Client().get('/api/no-existe')
        self.assertEqual(r.status_code, 404)
        self.assertIn('detalle', r.json())

    def test_las_respuestas_no_se_guardan_en_cache(self):
        r = Client().get('/api/salud')
        self.assertEqual(r['Cache-Control'], 'no-store')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')

    def test_peticion_que_modifica_exige_la_cabecera_de_la_aplicacion(self):
        c = ClienteApi(ajax=False)
        r = c.post('/api/sesion', {'usuario': 'x', 'contrasena': 'y'})
        self.assertEqual(r.status_code, 403)

    def test_sin_token_csrf_se_rechaza(self):
        c = Client(enforce_csrf_checks=True)
        r = c.post('/api/sesion', data='{}', content_type='application/json', HTTP_X_REQUESTED_WITH='GeoportalCEDESU')
        self.assertEqual(r.status_code, 403)
        self.assertIn('detalle', r.json())


class BitacoraTest(TestCase):
    def test_solo_se_agregan_registros(self):
        r = registrar(_PeticionFalsa(), 'prueba', usuario_texto='x')
        r.evento = 'otro'
        with self.assertRaises(PermissionError):
            r.save()
        with self.assertRaises(PermissionError):
            r.delete()
        with self.assertRaises(PermissionError):
            RegistroBitacora.objects.all().delete()
        with self.assertRaises(PermissionError):
            RegistroBitacora.objects.all().update(evento='x')
        self.assertEqual(RegistroBitacora.objects.count(), 1)


class _PeticionFalsa:
    META = {'REMOTE_ADDR': '127.0.0.1'}
    user = None


class ConfiguracionTest(TestCase):
    """En producción el servicio no arranca sin clave secreta ni hosts permitidos."""

    def _comprobar(self, **entorno):
        base = {k: v for k, v in os.environ.items() if not k.startswith('GEOPORTAL_') and k != 'DJANGO_SETTINGS_MODULE'}
        base.update(entorno)
        return subprocess.run([sys.executable, 'manage.py', 'check'], cwd=BACKEND, env=base, capture_output=True, text=True, timeout=120)

    def test_sin_clave_secreta_no_arranca(self):
        r = self._comprobar(GEOPORTAL_ALLOWED_HOSTS='ejemplo.test')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('GEOPORTAL_SECRET_KEY', r.stderr)

    def test_sin_hosts_permitidos_no_arranca(self):
        r = self._comprobar(GEOPORTAL_SECRET_KEY='x' * 60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('GEOPORTAL_ALLOWED_HOSTS', r.stderr)

    def test_una_url_de_redis_invalida_no_arranca(self):
        r = self._comprobar(GEOPORTAL_SECRET_KEY='x' * 60, GEOPORTAL_ALLOWED_HOSTS='ejemplo.test', GEOPORTAL_REDIS_URL='http://redis:6379')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('GEOPORTAL_REDIS_URL', r.stderr)

    def test_con_la_configuracion_minima_arranca(self):
        with tempfile.TemporaryDirectory() as carpeta:
            r = self._comprobar(GEOPORTAL_SECRET_KEY='x' * 60, GEOPORTAL_ALLOWED_HOSTS='ejemplo.test', GEOPORTAL_DATA_DIR=carpeta)
        self.assertEqual(r.returncode, 0, r.stderr)


class TareasTest(SimpleTestCase):
    """Fase D: Celery con Redis. Sin Redis las tareas corren en el mismo proceso; con Redis, en un worker."""

    def test_la_tarea_de_prueba_se_ejecuta(self):
        from nucleo.tasks import ping

        self.assertEqual(ping.apply().get(), 'pong')

    def test_solo_json_nunca_pickle(self):
        from config import celery_app

        self.assertEqual(celery_app.conf.accept_content, ['json'])
        self.assertEqual((celery_app.conf.task_serializer, celery_app.conf.result_serializer), ('json', 'json'))

    def test_la_configuracion_sigue_a_redis_url(self):
        from config import celery_app

        if settings.REDIS_URL:
            self.assertEqual((celery_app.conf.broker_url, celery_app.conf.task_always_eager), (settings.REDIS_URL, False))
        else:
            self.assertEqual((celery_app.conf.broker_url, celery_app.conf.task_always_eager), ('memory://', True))

    def test_sin_redis_el_chequeo_de_despliegue_avisa(self):
        from nucleo.checks import tareas_en_segundo_plano

        with self.settings(REDIS_URL=None):
            self.assertEqual([a.id for a in tareas_en_segundo_plano(None)], ['nucleo.W001'])
        with self.settings(REDIS_URL='redis://redis:6379/0'):
            self.assertEqual(tareas_en_segundo_plano(None), [])

    @unittest.skipUnless(settings.REDIS_URL, 'Sin GEOPORTAL_REDIS_URL no hay Redis con el cual hablar.')
    def test_redis_responde(self):
        from config import celery_app

        with celery_app.connection_for_write() as conexion:
            conexion.ensure_connection(max_retries=2)
            cliente = conexion.default_channel.client
            self.assertTrue(cliente.ping())
