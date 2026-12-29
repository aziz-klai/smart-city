import csv
import hashlib
import random
from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from utilisateurs.services.ia.calendrier import TUNIS
from utilisateurs.services.ia.storage import chemin_dataset_demo


CHAMPS = (
    'profil_id',
    'date_heure',
    'succes',
    'ip_pseudonym',
    'navigateur',
    'echecs_recents',
    'anomalie_simulee',
)
NAVIGATEURS = ('Chrome', 'Firefox', 'Edge', 'Safari', 'Opera')


def _ip_demo(profil, variante='habituelle'):
    empreinte = hashlib.sha256(f'{profil}:{variante}'.encode()).hexdigest()[:20]
    return f'demo-{empreinte}'


# Probabilité de présence relative au rythme propre à chaque agent.
ACTIVITE = (1.30, 1.08, 1.02, 1.00, 0.68, 0.20, 0.0)


def _heure_habituelle(rng, profil, samedi):
    if samedi or rng.random() < profil['matin']:
        centre = profil['arrivee']
    else:
        centre = profil['retour']
    minute = round(rng.gauss(centre, profil['dispersion']))
    return min(max(minute, 7 * 60), (12 if samedi else 18) * 60 - 1)


class Command(BaseCommand):
    help = 'Génère un historique synthétique de connexions, sans créer de comptes.'

    def add_arguments(self, parser):
        parser.add_argument('--jours', type=int, default=90)
        parser.add_argument('--seed', type=int, default=42)
        parser.add_argument('--fin', type=date.fromisoformat, help='Dernier jour inclus (AAAA-MM-JJ)')

    def handle(self, *args, **options):
        jours = options['jours']
        if jours < 8:
            raise CommandError('Le nombre de jours doit être au moins égal à 8.')
        rng = random.Random(options['seed'])
        aujourd_hui = options['fin'] or timezone.localdate(timezone=TUNIS)
        debut = aujourd_hui - timedelta(days=jours - 1)
        profils = []
        for index in range(100):
            profils.append({
                'id': f'agent_demo_{index + 1:03}',
                'navigateur': rng.choice(NAVIGATEURS),
                'ip': _ip_demo(index),
                'activite': rng.uniform(0.40, 0.77),
                'arrivee': rng.randint(465, 600),
                'retour': rng.randint(780, 945),
                'matin': rng.uniform(0.55, 0.91),
                'dispersion': rng.randint(16, 55),
                'echec': rng.uniform(0.015, 0.085),
            })

        evenements = []
        for decalage_jour in range(jours):
            jour = debut + timedelta(days=decalage_jour)
            if jour.weekday() == 6:
                continue
            for profil in profils:
                probabilite = profil['activite'] * ACTIVITE[jour.weekday()]
                if rng.random() > probabilite:
                    continue
                nombre = 1 + int(rng.random() < 0.12)
                for _ in range(nombre):
                    minutes = _heure_habituelle(rng, profil, jour.weekday() == 5)
                    heure, minute = divmod(minutes, 60)
                    date_heure = timezone.make_aware(
                        datetime.combine(jour, time(hour=heure, minute=minute)),
                        TUNIS,
                    )
                    echec = rng.random() < profil['echec']
                    evenements.append({
                        'profil_id': profil['id'],
                        'date_heure': date_heure,
                        'succes': not echec,
                        'ip_pseudonym': profil['ip'],
                        'navigateur': profil['navigateur'],
                        'echecs_recents': int(echec and rng.random() < 0.35),
                        'anomalie_simulee': 0,
                    })

        if len(evenements) < 1000:
            raise CommandError('Génération trop petite; augmentez --jours.')

        nombre_sessions_anormales = max(1, round(len(evenements) * 0.03 / 4))
        dimanches = [
            debut + timedelta(days=i) for i in range(jours)
            if (debut + timedelta(days=i)).weekday() == 6
        ]
        tentatives_anormales = []
        for numero in range(nombre_sessions_anormales):
            agent = rng.choice(profils)
            profil = agent['id']
            dimanche = numero % 4 == 0
            jour = rng.choice(dimanches) if dimanche else rng.choice(evenements)['date_heure'].date()
            heure = rng.choice((9, 11, 15)) if dimanche else rng.choice((0, 1, 2, 3, 4, 5, 22, 23))
            ip = _ip_demo(profil, f'nouvelle-session-{numero}') if rng.random() < 0.85 else agent['ip']
            navigateur = rng.choice([n for n in NAVIGATEURS if n != agent['navigateur']])
            debut_session = datetime.combine(jour, time(heure, rng.randrange(57)), tzinfo=TUNIS)
            for echecs_precedents in range(4):
                tentatives_anormales.append({
                    'profil_id': profil,
                    'date_heure': debut_session + timedelta(minutes=echecs_precedents),
                    'succes': False,
                    'ip_pseudonym': ip,
                    'navigateur': navigateur,
                    'echecs_recents': echecs_precedents,
                    'anomalie_simulee': 1,
                })
        evenements.extend(tentatives_anormales)
        nombre_anomalies = len(tentatives_anormales)

        evenements.sort(key=lambda item: item['date_heure'])
        chemin = chemin_dataset_demo()
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with chemin.open('w', newline='', encoding='utf-8') as fichier:
            writer = csv.DictWriter(fichier, fieldnames=CHAMPS)
            writer.writeheader()
            for evenement in evenements:
                writer.writerow({
                    **evenement,
                    'date_heure': evenement['date_heure'].isoformat(),
                    'succes': int(evenement['succes']),
                })

        succes = sum(evenement['succes'] for evenement in evenements)
        self.stdout.write(self.style.SUCCESS('Dataset de démonstration généré.'))
        self.stdout.write(f'Fichier : {chemin}')
        self.stdout.write(f'Lignes : {len(evenements)}')
        self.stdout.write(
            f'Dates : {evenements[0]["date_heure"]:%Y-%m-%d %H:%M} '
            f'au {evenements[-1]["date_heure"]:%Y-%m-%d %H:%M}'
        )
        self.stdout.write(f'Succès : {succes}')
        self.stdout.write(f'Échecs : {len(evenements) - succes}')
        self.stdout.write(f'Anomalies simulées (évaluation seulement) : {nombre_anomalies}')
