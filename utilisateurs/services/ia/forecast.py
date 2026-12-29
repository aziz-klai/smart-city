from datetime import timedelta
from math import sqrt

from .calendrier import TUNIS

from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error


def construire_series_horaires(evenements):
    heures = {}
    for evenement in evenements:
        date_heure = evenement['date_heure'].astimezone(TUNIS)
        heure = date_heure.replace(minute=0, second=0, microsecond=0)
        heures[heure] = heures.get(heure, 0) + int(bool(evenement['succes']))
    if not heures:
        return [], []

    debut, fin = min(heures), max(heures)
    dates, valeurs = [], []
    date_heure = debut
    while date_heure <= fin:
        dates.append(date_heure)
        valeurs.append(heures.get(date_heure, 0))
        date_heure += timedelta(hours=1)
    return dates, valeurs


def _caracteristiques(date_heure, historique):
    index = len(historique)
    if index < 168:
        raise ValueError('168 heures d’historique sont nécessaires.')
    return [
        date_heure.hour,
        date_heure.weekday(),
        int(date_heure.weekday() >= 5),
        historique[index - 1],
        historique[index - 24],
        historique[index - 168],
        sum(historique[index - 24:index]) / 24,
    ]


def _modele():
    return RandomForestRegressor(
        n_estimators=160,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )


def entrainer_prevision(evenements):
    dates, valeurs = construire_series_horaires(evenements)
    lignes = [
        (_caracteristiques(dates[index], valeurs[:index]), valeurs[index])
        for index in range(168, len(valeurs))
    ]
    if len(lignes) < 48:
        raise ValueError(
            'Historique insuffisant : il faut au moins 216 heures de données.'
        )

    limite = max(1, int(len(lignes) * 0.8))
    apprentissage, test = lignes[:limite], lignes[limite:]
    if not test:
        raise ValueError('La période est trop courte pour séparer train et test.')

    modele_test = _modele()
    modele_test.fit(
        [ligne[0] for ligne in apprentissage],
        [ligne[1] for ligne in apprentissage],
    )
    historique_test = valeurs[:168 + limite]
    previsions_test = []
    for date_heure, _ in (
        (dates[index], valeurs[index])
        for index in range(168 + limite, len(dates))
    ):
        caracteristiques = _caracteristiques(date_heure, historique_test)
        prevision = max(0.0, float(modele_test.predict([caracteristiques])[0]))
        previsions_test.append(prevision)
        historique_test.append(prevision)

    reels_test = [ligne[1] for ligne in test]
    moyenne_reference = sum(ligne[1] for ligne in apprentissage) / len(apprentissage)
    baseline = [moyenne_reference] * len(reels_test)
    mae = mean_absolute_error(reels_test, previsions_test)
    rmse = sqrt(mean_squared_error(reels_test, previsions_test))
    baseline_mae = mean_absolute_error(reels_test, baseline)
    baseline_rmse = sqrt(mean_squared_error(reels_test, baseline))

    modele_final = _modele()
    modele_final.fit(
        [ligne[0] for ligne in lignes],
        [ligne[1] for ligne in lignes],
    )
    return {
        'modele': modele_final,
        'dernier_horaire': dates[-1],
        'historique': valeurs,
        'metriques': {
            'mae': float(mae),
            'rmse': float(rmse),
            'mae_reference': float(baseline_mae),
            'rmse_reference': float(baseline_rmse),
            'heures_test': len(reels_test),
        },
    }


def prevoir_sept_jours(bundle, dates, valeurs, *, jours_complets=False, reference=None):
    if len(valeurs) < 168:
        return []
    historique = list(valeurs)
    derniere_heure = dates[-1]
    resultats = []
    avance = 0
    if jours_complets:
        fin = (reference or derniere_heure).replace(hour=23)
        avance = int((fin - derniere_heure).total_seconds() // 3600)
        if avance < 0:
            return []
    for decalage in range(1, 169 + avance):
        date_heure = derniere_heure + timedelta(hours=decalage)
        caracteristiques = _caracteristiques(date_heure, historique)
        prevision = max(
            0.0,
            float(bundle['modele'].predict([caracteristiques])[0]),
        )
        resultats.append({'date_heure': date_heure, 'connexions': round(prevision, 2)})
        historique.append(prevision)
    return resultats[avance:]


def resumer_activite(previsions, duree_maintenance=4):
    if not previsions:
        return {'forte': [], 'faible': [], 'maintenance': None, 'prochain_pic': None}

    valeurs = [item['connexions'] for item in previsions]
    triees = sorted(valeurs)
    seuil_bas = triees[max(0, int(len(triees) * 0.25) - 1)]
    seuil_haut = triees[min(len(triees) - 1, int(len(triees) * 0.75))]
    forte = [item for item in previsions if item['connexions'] > 0 and item['connexions'] >= seuil_haut]
    faible = [item for item in previsions if item['connexions'] <= seuil_bas]
    prochain_pic = next(
        (item for item in forte if item['date_heure'] >= previsions[0]['date_heure']),
        None,
    )

    meilleurs = []
    for debut in range(len(previsions) - duree_maintenance + 1):
        plage = previsions[debut:debut + duree_maintenance]
        if all(
            plage[index]['date_heure'] + timedelta(hours=1)
            == plage[index + 1]['date_heure']
            for index in range(len(plage) - 1)
        ):
            meilleurs.append((sum(item['connexions'] for item in plage), plage[0]))
    maintenance = min(meilleurs, key=lambda element: (
        element[1]['date_heure'].weekday() != 6
        or element[1]['date_heure'].hour + duree_maintenance > 24,
        element[0],
    ))[1] if meilleurs else None
    return {
        'forte': forte,
        'faible': faible,
        'maintenance': maintenance,
        'prochain_pic': prochain_pic,
        'seuil_forte': seuil_haut,
        'seuil_faible': seuil_bas,
    }
