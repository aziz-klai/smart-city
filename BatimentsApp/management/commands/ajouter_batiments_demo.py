"""Ajoute (ou retire avec --supprimer) des bâtiments fictifs pour la démonstration."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from BatimentsApp.models import Batiment, Intervention

PREFIXE = '[Démo] '
# nom, type, capacité, état, âge en années, pannes en 2 ans, années depuis l'entretien
BATIMENTS = [
    ('Hôtel de ville', 'hv', 200, 'm', 58, 2, 6),
    ('Bibliothèque centrale', 'bib', 120, 'mv', 42, 3, 9),
    ('Centre culturel', 'cc', 350, 'b', 21, 0, 2),
    ('Complexe sportif', 'cs', 800, 'm', 35, 4, 4),
    ('Salle des fêtes', 'sm', 250, 'mv', 47, 2, None),
    ('Annexe administrative', 'adm', 60, 'm', 30, 1, 5),
    ('Gymnase du quartier nord', 'cs', 300, 'b', 6, 0, 1),
    ('Médiathèque', 'bib', 90, 'b', 3, 0, None),
]


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('--supprimer', action='store_true', help='Retire les bâtiments fictifs.')

    def handle(self, *args, **options):
        if options['supprimer']:
            demo = Batiment.objects.filter(nom__startswith=PREFIXE)
            nombre = demo.count()
            demo.delete()
            self.stdout.write(f'{nombre} bâtiments fictifs retirés.')
            return
        jour = timezone.localdate()
        ajoutes = 0
        for nom, type_, capacite, etat, age, pannes, entretien in BATIMENTS:
            batiment, cree = Batiment.objects.get_or_create(nom=PREFIXE + nom, defaults={
                'type': type_, 'adresse': 'Tunis', 'capacite': capacite, 'etat': etat,
                'description': 'Donnée fictive de démonstration.',
                'date': jour - timedelta(days=round(age * 365.25) + 30),
            })
            if not cree:
                continue
            ajoutes += 1
            for n in range(pannes):
                Intervention.objects.create(
                    batiment=batiment, nature='panne', date=jour - timedelta(days=60 + 150 * n),
                    cout=800 + 350 * n, description='Panne fictive')
            if entretien is not None:
                Intervention.objects.create(
                    batiment=batiment, nature='entretien',
                    date=jour - timedelta(days=round(entretien * 365.25)),
                    cout=2000, description='Entretien fictif')
        self.stdout.write(f'{ajoutes} bâtiments fictifs ajoutés.')
