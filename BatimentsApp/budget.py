"""Répartition optimale d'un budget de travaux entre les bâtiments.

Pour chaque bâtiment on choisit un niveau de travaux (ou aucun). C'est un
problème de sac à dos à choix multiples, résolu exactement par programmation
dynamique : aucune autre combinaison ne réduit davantage le risque pondéré.
"""
import math

import numpy as np

from .ia import ETATS, analyser, scores

BUDGET_MAX = 10_000_000
GAIN_MINIMUM = 2  # points de risque ; en dessous, les travaux ne valent pas la peine

# Hypothèses de coût, utilisées seulement sans devis. À ajuster par la municipalité.
SURFACE_PAR_PERSONNE = {'hv': 4, 'bib': 3, 'cc': 2, 'cs': 3, 'sm': 1.5, 'adm': 6, 'a': 3}  # m²
TARIF_RENOVATION = {'b': 80, 'm': 200, 'mv': 400}  # DT par m²

# (code, libellé, part du coût d'une rénovation complète)
TRAVAUX = (
    ('entretien', 'Entretien', 0.10),
    ('reparation', 'Réparation', 0.40),
    ('renovation', 'Rénovation complète', 1.0),
)


def cout_renovation(batiment):
    """Devis s'il existe, sinon estimation selon le type, la capacité et l'état."""
    if batiment.devis_renovation:
        return batiment.devis_renovation
    surface = max(20, batiment.capacite * SURFACE_PAR_PERSONNE[batiment.type])
    return math.ceil(surface * TARIF_RENOVATION[batiment.etat] / 100) * 100


def apres_travaux(profil, code):
    """Profil du bâtiment une fois les travaux terminés."""
    profil = {**profil, 'sans_entretien': 0}
    if code == 'reparation':
        profil.update(etat=max(0, profil['etat'] - 1), pannes=0)
    elif code == 'renovation':
        profil.update(etat=ETATS.index('b'), pannes=0, age=0)
    return profil


def importance(batiment):
    """De 1 à 2 : à risque égal, un bâtiment qui accueille plus de monde passe avant."""
    return 1 + min(batiment.capacite, 1000) / 1000


def _optimiser(groupes, budget):
    """Choisit au plus une option par groupe. Renvoie l'option retenue ou None."""
    pas = max(1, math.ceil(budget / 200_000))  # exact au dinar jusqu'à 200 000 DT
    capacite = budget // pas
    meilleur = np.zeros(capacite + 1)
    choix = np.full((len(groupes), capacite + 1), -1, dtype=np.int8)
    for g, options in enumerate(groupes):
        precedent = meilleur.copy()
        for o, option in enumerate(options):
            cout = math.ceil(option['cout'] / pas)
            if cout > capacite:
                continue
            # À gain égal, la solution la moins chère l'emporte.
            candidat = precedent[:capacite + 1 - cout] + option['valeur'] - cout * 1e-9
            mieux = candidat > meilleur[cout:]
            meilleur[cout:][mieux] = candidat[mieux]
            choix[g, cout:][mieux] = o
    retenus = [None] * len(groupes)
    reste = capacite
    for g in range(len(groupes) - 1, -1, -1):
        o = choix[g, reste]
        if o >= 0:
            retenus[g] = groupes[g][o]
            reste -= math.ceil(retenus[g]['cout'] / pas)
    return retenus


def planifier(batiments, budget):
    """Plan de travaux pour un budget en dinars."""
    analyses = analyser(batiments)
    resultats = iter(scores([
        apres_travaux(a['profil'], code) for a in analyses for code, _, _ in TRAVAUX
    ]))
    groupes = []
    for analyse in analyses:
        batiment = analyse['batiment']
        analyse['cout_renovation'] = cout_renovation(batiment)
        options = []
        for code, label, part in TRAVAUX:
            apres = round(next(resultats))
            gain = analyse['risque'] - apres
            # À risque faible, un entretien suffit : pas de gros travaux inutiles.
            autorise = code == 'entretien' or analyse['niveau']['code'] != 'faible'
            if autorise and gain >= GAIN_MINIMUM:
                options.append({
                    'code': code, 'label': label, 'apres': apres, 'gain': gain,
                    'cout': math.ceil(analyse['cout_renovation'] * part),
                    'valeur': gain * importance(batiment),
                })
        groupes.append(options)

    retenus = _optimiser(groupes, budget)

    # Comparaison : tout rénover en partant du plus risqué, tant que le budget suffit.
    reste_simple, gain_simple = budget, 0
    for options in groupes:
        complet = next((o for o in options if o['code'] == 'renovation'), None)
        if complet and complet['cout'] <= reste_simple:
            reste_simple -= complet['cout']
            gain_simple += complet['valeur']

    plan, attente = [], []
    for analyse, options, option in zip(analyses, groupes, retenus):
        if option:
            plan.append({
                **analyse, 'travaux': option,
                'part': round(option['cout'] * 100 / budget, 1),
            })
        else:
            analyse['minimum'] = min((o['cout'] for o in options), default=None)
            attente.append(analyse)
    plan.sort(key=lambda p: (-p['risque'], p['batiment'].nom))
    depense = sum(p['travaux']['cout'] for p in plan)
    gain = sum(p['travaux']['valeur'] for p in plan)
    total = len(analyses)
    return {
        'budget': budget,
        'plan': plan,
        'attente': attente,
        'depense': depense,
        'reste': budget - depense,
        'cout_total': sum(a['cout_renovation'] for a in analyses),
        'risque_avant': round(sum(a['risque'] for a in analyses) / total) if total else 0,
        'risque_apres': round(
            (sum(a['risque'] for a in attente) + sum(p['travaux']['apres'] for p in plan)) / total
        ) if total else 0,
        'gain': round(gain),
        'gain_simple': round(gain_simple),
    }
