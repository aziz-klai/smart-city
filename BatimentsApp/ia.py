"""IA du module Bâtiments : risque de panne dans les 12 prochains mois.

Le modèle est local (scikit-learn) et s'entraîne avec la commande
`python manage.py entrainer_maintenance`.
"""
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

import joblib
from django.utils import timezone

from .models import Batiment

FICHIER = Path(__file__).parent / 'modele_maintenance.joblib'
TYPES = [code for code, _ in Batiment.TYPE_CHOICES]
ETATS = [code for code, _ in Batiment.ETAT_CHOICES]  # du meilleur au pire
VARIABLES = ('age', 'etat', 'capacite', 'pannes', 'sans_entretien')
SEUIL_MODERE, SEUIL_ELEVE = 35, 65


class ModeleIndisponible(Exception):
    """Le modèle n'est pas entraîné ou son fichier est illisible."""


@lru_cache(maxsize=1)
def _charger(_modification):
    return joblib.load(FICHIER)


def charger_modele():
    try:
        return _charger(FICHIER.stat().st_mtime_ns)
    except Exception as erreur:
        raise ModeleIndisponible('Modèle absent ou illisible.') from erreur


def vecteur(profil):
    """Transforme un profil en nombres ; le type devient une colonne par valeur."""
    return [profil[v] for v in VARIABLES] + [int(profil['type'] == t) for t in TYPES]


def _annees(debut, fin):
    return max(0, round((fin - debut).days / 365.25, 1))


def profil_batiment(batiment, aujourd_hui=None):
    """Résume un bâtiment et ses interventions passées pour le modèle."""
    aujourd_hui = aujourd_hui or timezone.localdate()
    passees = [i for i in batiment.interventions.all() if i.date <= aujourd_hui]
    renovations = [i.date for i in passees if i.nature == 'renovation']
    entretiens = [i.date for i in passees if i.nature in ('entretien', 'renovation')]
    # Une rénovation complète remet le compteur d'âge à zéro.
    age = _annees(max([batiment.date, *renovations]), aujourd_hui)
    depuis = _annees(max(entretiens), aujourd_hui) if entretiens else age
    return {
        'type': batiment.type,
        'age': age,
        'etat': ETATS.index(batiment.etat),
        'capacite': batiment.capacite,
        'pannes': sum(
            i.nature == 'panne' and i.date > aujourd_hui - timedelta(days=730) for i in passees
        ),
        'sans_entretien': min(age, depuis),
        'entretien_connu': bool(entretiens),
        'renove': bool(renovations),
    }


def scores(profils):
    """Risque de 0 à 100 pour chaque profil."""
    if not profils:
        return []
    probabilites = charger_modele()['modele'].predict_proba([vecteur(p) for p in profils])
    return [round(float(p[1]) * 100, 1) for p in probabilites]


def niveau(score):
    if score >= SEUIL_ELEVE:
        return {'code': 'eleve', 'label': 'Élevé', 'couleur': '#dc2626'}
    if score >= SEUIL_MODERE:
        return {'code': 'modere', 'label': 'Modéré', 'couleur': '#d97706'}
    return {'code': 'faible', 'label': 'Faible', 'couleur': '#16a34a'}


def _nombre(valeur, mot):
    return f"{valeur} {mot}{'s' if valeur > 1 else ''}"


def _textes(profil):
    depuis = ('rénovation' if profil['renove'] else 'mise en service')
    entretien = (
        f"{_nombre(int(profil['sans_entretien']), 'an')} sans entretien"
        if profil['entretien_connu'] else 'aucun entretien enregistré'
    )
    return {
        'age': f"{_nombre(int(profil['age']), 'an')} depuis la {depuis}",
        'etat': ('état bon', 'état moyen', 'état mauvais')[profil['etat']],
        'pannes': f"{_nombre(profil['pannes'], 'panne')} en 2 ans",
        'sans_entretien': entretien,
    }


def analyser(batiments):
    """Score, niveau et explication de chaque bâtiment, du plus au moins risqué."""
    batiments = list(batiments)
    profils = [profil_batiment(b) for b in batiments]
    # Explication : de combien le risque baisserait-il si ce facteur était idéal ?
    facteurs = ('age', 'etat', 'pannes', 'sans_entretien')
    scenarios = []
    for profil in profils:
        scenarios.append(profil)
        scenarios.extend({**profil, facteur: 0} for facteur in facteurs)
    resultats = scores(scenarios)
    taille = len(facteurs) + 1

    analyses = []
    for index, (batiment, profil) in enumerate(zip(batiments, profils)):
        risque, *sans = resultats[index * taille:(index + 1) * taille]
        textes = _textes(profil)
        raisons = sorted(
            ({'texte': textes[f], 'points': round(risque - s)} for f, s in zip(facteurs, sans)),
            key=lambda r: -r['points'],
        )
        analyses.append({
            'batiment': batiment,
            'profil': profil,
            'risque': round(risque),
            'niveau': niveau(round(risque)),
            'raisons': [r for r in raisons if r['points'] >= 3],
        })
    return sorted(analyses, key=lambda a: (-a['risque'], a['batiment'].nom))
