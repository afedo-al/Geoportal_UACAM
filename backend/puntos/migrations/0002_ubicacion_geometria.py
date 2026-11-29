"""Fase C: la ubicación del punto pasa de dos números (lat, lon) a una geometría PostGIS con SRID 4326.

Orden: se añade `ubicacion` vacía, se copian las coordenadas de cada punto existente, se hace obligatoria y se
retiran `lat` y `lon`. La migración se puede revertir: al volver atrás se recuperan `lat` y `lon` desde la geometría.
"""
import django.contrib.gis.db.models.fields
from django.contrib.gis.geos import Point
from django.db import migrations, models

LOTE = 1000


def a_geometria(apps, schema_editor):
    Punto = apps.get_model('puntos', 'Punto')
    pendientes = []
    for p in Punto.objects.using(schema_editor.connection.alias).only('id', 'lat', 'lon').iterator(chunk_size=LOTE):
        p.ubicacion = Point(p.lon, p.lat, srid=4326)
        pendientes.append(p)
        if len(pendientes) >= LOTE:
            Punto.objects.bulk_update(pendientes, ['ubicacion'])
            pendientes = []
    if pendientes:
        Punto.objects.bulk_update(pendientes, ['ubicacion'])


def a_numeros(apps, schema_editor):
    Punto = apps.get_model('puntos', 'Punto')
    pendientes = []
    for p in Punto.objects.using(schema_editor.connection.alias).only('id', 'ubicacion').iterator(chunk_size=LOTE):
        p.lon, p.lat = p.ubicacion.x, p.ubicacion.y
        pendientes.append(p)
        if len(pendientes) >= LOTE:
            Punto.objects.bulk_update(pendientes, ['lat', 'lon'])
            pendientes = []
    if pendientes:
        Punto.objects.bulk_update(pendientes, ['lat', 'lon'])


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
