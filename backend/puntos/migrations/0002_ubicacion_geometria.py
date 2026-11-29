"""Fase C: la ubicación del punto pasa de dos números (lat, lon) a una geometría PostGIS con SRID 4326.

Orden: se añade `ubicacion` vacía, se copian las coordenadas de cada punto existente, se hace obligatoria y se
retiran `lat` y `lon`. La migración se puede revertir: al volver atrás se recuperan `lat` y `lon` desde la geometría.
"""
import django.contrib.gis.db.models.fields
from django.contrib.gis.geos import Point
from django.db import migrations, models

LOTE = 1000


def _actualizar_por_lotes(Punto, alias, filas, campos):
    # Las filas ya están leídas en una lista: no se escribe en la tabla mientras se recorre con un cursor abierto
    # (en SQLite no hay aislamiento entre consultas de la misma conexión).
    for inicio in range(0, len(filas), LOTE):
        Punto.objects.using(alias).bulk_update(filas[inicio:inicio + LOTE], campos)


def a_geometria(apps, schema_editor):
    Punto = apps.get_model('puntos', 'Punto')
    alias = schema_editor.connection.alias
    filas = [
        Punto(id=id, ubicacion=Point(lon, lat, srid=4326))
        for id, lat, lon in Punto.objects.using(alias).values_list('id', 'lat', 'lon')
    ]
    _actualizar_por_lotes(Punto, alias, filas, ['ubicacion'])


def a_numeros(apps, schema_editor):
    Punto = apps.get_model('puntos', 'Punto')
    alias = schema_editor.connection.alias
    filas = [
        Punto(id=id, lat=u.y, lon=u.x)
        for id, u in Punto.objects.using(alias).values_list('id', 'ubicacion')
    ]
    _actualizar_por_lotes(Punto, alias, filas, ['lat', 'lon'])


class Migration(migrations.Migration):

    dependencies = [
        ('puntos', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='punto',
            name='ubicacion',
            field=django.contrib.gis.db.models.fields.PointField(null=True, srid=4326),
        ),
        # lat y lon se vuelven opcionales para que la migración inversa pueda recrearlas con filas existentes.
        migrations.AlterField(model_name='punto', name='lat', field=models.FloatField(null=True)),
        migrations.AlterField(model_name='punto', name='lon', field=models.FloatField(null=True)),
        migrations.RunPython(a_geometria, a_numeros),
        migrations.AlterField(
            model_name='punto',
            name='ubicacion',
            field=django.contrib.gis.db.models.fields.PointField(srid=4326),
        ),
        migrations.RemoveField(model_name='punto', name='lat'),
        migrations.RemoveField(model_name='punto', name='lon'),
    ]
