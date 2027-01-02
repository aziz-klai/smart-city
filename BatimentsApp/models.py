from django.core.validators import MinValueValidator
from django.db import models

class Batiment(models.Model):
    TYPE_CHOICES = [
        ('hv', 'Hotel de ville'),
        ('bib', 'Bibliotheque'),
        ('cc', 'Centre culturel'),
        ('cs', 'Centre sportif'),
        ('sm', 'Salle municipale'),
        ('adm', 'Batiment administratif'),
        ('a', 'Autre'),
    ]
    ETAT_CHOICES = [
        ('b', 'Bon'),
        ('m', 'Moyen'),
        ('mv', 'Mauvais'),
    ]

    id_batiment = models.AutoField(primary_key=True)
    nom = models.CharField(max_length=100, null=False, blank=False)
    type = models.CharField(max_length=5, choices=TYPE_CHOICES)
    adresse = models.CharField(max_length=255, null=False, blank=False)
    description = models.TextField(blank=True)
    capacite = models.PositiveIntegerField(null=False, blank=False)
    horaires = models.CharField(max_length=100, blank=True)  # ex: "Lun-Ven 08:00-17:00"
    etat = models.CharField(max_length=2, choices=ETAT_CHOICES, default='b')
    date = models.DateField(null=False, blank=False)  # date de création / mise en service
    # Prix réel d'une rénovation complète ; vide = l'application l'estime.
    devis_renovation = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)],
        verbose_name='Devis de rénovation (DT)',
    )

    def __str__(self):
        return self.nom


class Intervention(models.Model):
    """Historique des pannes et des travaux, utilisé par la maintenance prédictive."""

    NATURE_CHOICES = [
        ('panne', 'Panne réparée'),
        ('entretien', 'Entretien'),
        ('renovation', 'Rénovation'),
    ]

    batiment = models.ForeignKey(Batiment, on_delete=models.CASCADE, related_name='interventions')
    nature = models.CharField(max_length=10, choices=NATURE_CHOICES)
    date = models.DateField()
    cout = models.PositiveIntegerField(default=0, verbose_name='Coût (DT)')
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-date', '-pk']

    def __str__(self):
        return f'{self.get_nature_display()} - {self.batiment} ({self.date})'
