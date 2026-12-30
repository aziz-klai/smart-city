from django.db import models
from django.core.validators import MinValueValidator

class Transport(models.Model):
    JOUR_CIRCULATION_CHOICES = [
        ('lundi', 'Lundi'),
        ('mardi', 'Mardi'),
        ('mercredi', 'Mercredi'),
        ('jeudi', 'Jeudi'),
        ('vendredi', 'Vendredi'),
        ('samedi', 'Samedi'),
        ('dimanche', 'Dimanche'),
    ]

    TYPE_VEHICULE_CHOICES = [
        ('Bus', 'Bus'),
        ('Minibus', 'Minibus'),
        ('Tramway', 'Tramway'),
        ('Métro', 'Métro'),
        ('Trolleybus', 'Trolleybus'),
        ('Train', 'Train'),
        ('Taxi collectif', 'Taxi collectif'),
        ('Autre', 'Autre'),
    ]

    ETAT_CHOICES = [
        ('disponible', 'Disponible'),
        ('maintenance', 'En maintenance'),
        ('hors_service', 'Hors service'),
    ]
    id = models.AutoField(primary_key=True, verbose_name='Identifiant')
    numeroLigne = models.CharField(max_length=20, verbose_name='Numéro de ligne')
    depart = models.CharField(max_length=100, verbose_name='Départ')
    destination = models.CharField(max_length=100, verbose_name='Destination')
    matricule_vehicule = models.CharField(
        max_length=20,
        null=True,
        verbose_name='Matricule du véhicule',
    )
    type_vehicule = models.CharField(
        max_length=50,
        choices=TYPE_VEHICULE_CHOICES,
        null=True,
        verbose_name='Type de véhicule',
    )
    capacite = models.PositiveIntegerField(
        null=True,
        validators=[MinValueValidator(1)],
        verbose_name='Capacité (places)',
    )
    heure_depart = models.TimeField(null=True, verbose_name='Heure de départ')
    heure_arrivee = models.TimeField(null=True, verbose_name="Heure d'arrivée")
    jourdecirculation = models.CharField(
        max_length=100,
        null=True,
        verbose_name='Jours de circulation',
    )
    etat = models.CharField(
        max_length=20,
        choices=ETAT_CHOICES,
        default='disponible',
        verbose_name='État',
    )
    dateCreation = models.DateField(auto_now_add=True, verbose_name='Date de création')

    def __str__(self):
        return f"Ligne {self.numeroLigne} : {self.depart} → {self.destination}"

    @property
    def liste_jours(self):
        return [
            jour.strip()
            for jour in (self.jourdecirculation or '').split(',')
            if jour.strip()
        ]

    def get_jourdecirculation_display(self):
        libelles = dict(self.JOUR_CIRCULATION_CHOICES)
        return ', '.join(libelles.get(jour, jour) for jour in self.liste_jours)