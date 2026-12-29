from collections import Counter
from functools import lru_cache
import csv
import hashlib
from datetime import datetime, time, timedelta

from django.utils import timezone

from .calendrier import TUNIS, horaire_habituel
from .anomaly import analyser_evenement, construire_caracteristiques
from .storage import charger_modele, chemin_dataset_demo


def charger_evenements_demo():
    chemin = chemin_dataset_demo()
    info = chemin.stat()
    return _lire_demo(chemin, info.st_mtime_ns, info.st_size, info.st_ino)


@lru_cache(maxsize=1)
def _lire_demo(chemin, modification_ns, taille, identifiant):
    # Les consommateurs traitent cet historique partagé en lecture seule.
    with chemin.open(newline='', encoding='utf-8') as fichier:
        return [
            {
                'profil_id': ligne['profil_id'],
                'date_heure': datetime.fromisoformat(ligne['date_heure']).astimezone(TUNIS),
                'succes': ligne['succes'] == '1',
                'ip_pseudonym': ligne['ip_pseudonym'],
                'navigateur': ligne['navigateur'],
                'echecs_recents': int(ligne['echecs_recents']),
                'anomalie_simulee': ligne['anomalie_simulee'] == '1',
            }
            for ligne in csv.DictReader(fichier)
        ]


def profils_demo(evenements):
    totaux = {}
    for evenement in evenements:
        profil = evenement['profil_id']
        totaux[profil] = totaux.get(profil, 0) + 1
    return sorted(
        (profil for profil, total in totaux.items() if total >= 5),
        key=str,
    )


def anomalies_predit(evenements, bundle):
    if not evenements:
        return []
    evenements = sorted(evenements, key=lambda e: e["date_heure"])
    caracteristiques = construire_caracteristiques(evenements)
    predictions = bundle['modele'].predict(caracteristiques)
    resultats = []
    for evenement, ligne, prediction in zip(evenements, caracteristiques, predictions):
        indices = ['Dimanche, jour de fermeture administrative.'] if ligne[6] else []
        if ligne[0] >= 4:
            indices.append(f'Horaire inhabituel : écart de {ligne[0]} h.')
        if ligne[1] >= 3:
            indices.append(f'{ligne[1]} échecs récents.')
        if ligne[2]:
            indices.append('Nouveau navigateur.')
        if ligne[3]:
            indices.append('Nouvelle adresse IP.')
        independants = ligne[0] >= 4 or ligne[1] >= 3 or ligne[2] or ligne[3]
        if prediction == -1 and ligne[4] and independants:
            resultats.append({
                'date_heure': evenement['date_heure'],
                'identifiant': evenement['profil_id'],
                'succes': evenement['succes'],
                'statut': 'Simulation',
                'navigateur': evenement['navigateur'],
                'ip': evenement['ip_pseudonym'],
                'echecs': evenement['echecs_recents'],
                'indices': indices,
                'niveau_risque': (
                    'eleve'
                    if ligne[1] >= 5 or (
                        ligne[0] >= 4
                        and ligne[1] >= 3
                        and ligne[2]
                        and ligne[3]
                    )
                    else 'modere'
                ),
            })
    return resultats


def simuler_connexion_inhabituelle(profil_id=None, scenario='inhabituelle'):
    evenements = charger_evenements_demo()
    disponibles = profils_demo(evenements)
    if not disponibles:
        raise ValueError('Aucun profil de démonstration n’a assez d’historique.')
    if profil_id not in disponibles or scenario not in ('habituelle', 'inhabituelle'):
        raise ValueError('Profil ou scénario invalide.')
    historique = [
        evenement for evenement in evenements
        if evenement['profil_id'] == profil_id
    ]
    navigateur_habituel = next(
        (evenement['navigateur'] for evenement in reversed(historique) if evenement['navigateur']),
        '',
    )
    ip_habituelle = next(
        (evenement['ip_pseudonym'] for evenement in reversed(historique) if evenement['ip_pseudonym']),
        '',
    )
    maintenant = timezone.now().astimezone(TUNIS)
    date_demo = maintenant.date() - timedelta(days=1 + int(maintenant.hour < 3))
    # Garder les événements antérieurs à la tentative simulée.
    semaines = (date_demo - historique[-1]['date_heure'].astimezone(TUNIS).date()).days // 7
    historique = [dict(e, date_heure=e['date_heure'] + timedelta(weeks=semaines)) for e in historique]
    date_heure = timezone.make_aware(
        datetime.combine(date_demo + timedelta(days=1), time(hour=3)),
        TUNIS,
    )
    bundle = charger_modele('anomalie', 'demo')
    if scenario == 'habituelle':
        succes = [e for e in historique if e['succes']]
        if not succes:
            raise ValueError('Aucune habitude disponible.')
        heure = Counter(e['date_heure'].hour for e in succes).most_common(1)[0][0]
        while (not horaire_habituel(date_heure.replace(hour=heure))
               or date_heure.replace(hour=heure) > maintenant):
            if not 7 <= heure < 18:
                raise ValueError('Horaire professionnel indisponible.')
            date_heure -= timedelta(days=1)
        while historique[-1]['date_heure'] >= date_heure.replace(hour=heure):
            historique = [dict(e, date_heure=e['date_heure'] - timedelta(weeks=1)) for e in historique]
        appareils = Counter(
            (e['navigateur'], e['ip_pseudonym']) for e in succes
            if e['date_heure'].hour == heure and e['navigateur'] and e['ip_pseudonym']
        )
        if not appareils:
            raise ValueError('Appareil habituel indisponible.')
        navigateur, ip = appareils.most_common(1)[0][0]
        courant = dict(profil_id=profil_id, date_heure=date_heure.replace(hour=heure),
                       succes=True, navigateur=navigateur, ip_pseudonym=ip, echecs_recents=0)
        return {**courant, **analyser_evenement(bundle, courant, historique)}

    echecs_simules = [
        {
            'profil_id': profil_id,
            'date_heure': date_heure - timedelta(minutes=3 - numero),
            'succes': False,
            'ip_pseudonym': ip_habituelle,
            'navigateur': navigateur_habituel,
            'echecs_recents': numero,
        }
        for numero in range(3)
    ]
    courant = {
        'profil_id': profil_id,
        'date_heure': date_heure,
        'succes': False,
        'ip_pseudonym': 'demo-' + hashlib.sha256(
            f'{profil_id}:simulation-ip'.encode()
        ).hexdigest()[:20],
        'navigateur': 'Navigateur de simulation',
        'echecs_recents': len(echecs_simules),
    }
    return {
        **courant,
        'habitude': (f"{Counter(e['date_heure'].hour for e in historique if e['succes']).most_common(1)[0][0]:02d} h"
                     if sum(e['succes'] for e in historique) >= 3 else None),
        **analyser_evenement(bundle, courant, [*historique, *echecs_simules]),
    }
