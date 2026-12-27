import django.core.validators
from django.db import migrations, models


JOURS = [
    ('lundi', 'Lundi'),
    ('mardi', 'Mardi'),
    ('mercredi', 'Mercredi'),
    ('jeudi', 'Jeudi'),
    ('vendredi', 'Vendredi'),
    ('samedi', 'Samedi'),
    ('dimanche', 'Dimanche'),
]


def migrer_etats_et_jours(apps, schema_editor):
    Transport = apps.get_model('TransportApp', 'Transport')
    Transport.objects.filter(etat='actif').update(etat='disponible')
    Transport.objects.filter(jourdecirculation='tous_les_jours').update(
        jourdecirculation=','.join(jour for jour, _ in JOURS),
    )


def annuler_migration_etats_et_jours(apps, schema_editor):
    Transport = apps.get_model('TransportApp', 'Transport')
    Transport.objects.filter(etat='disponible').update(etat='actif')
    Transport.objects.filter(
        jourdecirculation=','.join(jour for jour, _ in JOURS),
    ).update(jourdecirculation='tous_les_jours')


class Migration(migrations.Migration):

    dependencies = [
        ('TransportApp', '0003_alter_transport_id'),
    ]

    operations = [
        migrations.AlterField(
            model_name='transport',
            name='jourdecirculation',
            field=models.CharField(
                max_length=100,
                null=True,
                verbose_name='Jours de circulation',
            ),
        ),
        migrations.RunPython(
            migrer_etats_et_jours,
            annuler_migration_etats_et_jours,
        ),
        migrations.AlterField(
            model_name='transport',
            name='id',
            field=models.AutoField(
                primary_key=True,
                serialize=False,
                verbose_name='Identifiant',
            ),
        ),
        migrations.AlterField(
            model_name='transport',
            name='etat',
            field=models.CharField(
                choices=[
                    ('disponible', 'Disponible'),
                    ('maintenance', 'En maintenance'),
                    ('hors_service', 'Hors service'),
                ],
                default='disponible',
                max_length=20,
                verbose_name='État',
            ),
        ),
        migrations.AlterField(
            model_name='transport',
            name='numeroLigne',
            field=models.CharField(max_length=20, verbose_name='Numéro de ligne'),
        ),
        migrations.AlterField(
            model_name='transport',
            name='depart',
            field=models.CharField(max_length=100, verbose_name='Départ'),
        ),
        migrations.AlterField(
            model_name='transport',
            name='destination',
            field=models.CharField(max_length=100, verbose_name='Destination'),
        ),
        migrations.AlterField(
            model_name='transport',
            name='matricule_vehicule',
            field=models.CharField(
                max_length=20,
                null=True,
                verbose_name='Matricule du véhicule',
            ),
        ),
        migrations.AlterField(
            model_name='transport',
            name='type_vehicule',
            field=models.CharField(
                choices=[
                    ('Bus', 'Bus'),
                    ('Minibus', 'Minibus'),
                    ('Tramway', 'Tramway'),
                    ('Métro', 'Métro'),
                    ('Trolleybus', 'Trolleybus'),
                    ('Train', 'Train'),
                    ('Taxi collectif', 'Taxi collectif'),
                    ('Autre', 'Autre'),
                ],
                max_length=50,
                null=True,
                verbose_name='Type de véhicule',
            ),
        ),
        migrations.AlterField(
            model_name='transport',
            name='capacite',
            field=models.PositiveIntegerField(
                null=True,
                validators=[django.core.validators.MinValueValidator(1)],
                verbose_name='Capacité (places)',
            ),
        ),
        migrations.AlterField(
            model_name='transport',
            name='heure_depart',
            field=models.TimeField(null=True, verbose_name='Heure de départ'),
        ),
        migrations.AlterField(
            model_name='transport',
            name='heure_arrivee',
            field=models.TimeField(null=True, verbose_name="Heure d'arrivée"),
        ),
        migrations.AlterField(
            model_name='transport',
            name='dateCreation',
            field=models.DateField(
                auto_now_add=True,
                verbose_name='Date de création',
            ),
        ),
    ]
