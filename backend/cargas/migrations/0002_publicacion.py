from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('cargas', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='carga',
            name='nota',
            field=models.CharField(blank=True, max_length=2000),
        ),
        migrations.AddField(
            model_name='carga',
            name='revisor',
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name='carga',
            name='publicada',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='carga',
            name='simbologia',
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name='carga',
            constraint=models.UniqueConstraint(condition=models.Q(('estado', 'publicada')), fields=('layer_key',), name='carga_una_publicada'),
        ),
    ]
