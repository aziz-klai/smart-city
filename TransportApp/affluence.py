from collections import defaultdict
from pathlib import Path

import joblib


MODEL_PATH = Path(__file__).resolve().parent / 'artifacts' / 'affluence_model.joblib'


def _cle_ligne(numero_ligne):
    return numero_ligne.casefold()


def _cle_destination(destination):
    return destination.casefold()


def _moyenne(totaux, nombre):
    return totaux / nombre if nombre else 0.0


def construire_caracteristiques(historiques):
    historiques = sorted(
        historiques,
        key=lambda trajet: (trajet.date, trajet.heure, trajet.pk or 0),
    )
    totaux_ligne = defaultdict(float)
    nombres_ligne = defaultdict(int)
    totaux_destination = defaultdict(float)
    nombres_destination = defaultdict(int)
    totaux_ligne_destination = defaultdict(float)
    nombres_ligne_destination = defaultdict(int)
    caracteristiques = []
    cibles = []
    dates = []
    index = 0

    while index < len(historiques):
        date_trajet = historiques[index].date
        fin_journee = index
        while fin_journee < len(historiques) and historiques[fin_journee].date == date_trajet:
            fin_journee += 1

        nouveaux_totaux = []
        for trajet in historiques[index:fin_journee]:
            ligne = _cle_ligne(trajet.numero_ligne)
            destination = _cle_destination(trajet.destination)
            cle_ligne_destination = (ligne, destination)
            caracteristiques.append({
                'numero_ligne': trajet.numero_ligne,
                'destination': trajet.destination,
                'jour_semaine': trajet.date.weekday(),
                'heure': trajet.heure.hour + trajet.heure.minute / 60,
                'moyenne_ligne': _moyenne(
                    totaux_ligne[ligne],
                    nombres_ligne[ligne],
                ),
                'moyenne_destination': _moyenne(
                    totaux_destination[destination],
                    nombres_destination[destination],
                ),
                'moyenne_ligne_destination': _moyenne(
                    totaux_ligne_destination[cle_ligne_destination],
                    nombres_ligne_destination[cle_ligne_destination],
                ),
            })
            cibles.append(trajet.nb_passagers / trajet.capacite)
            dates.append(trajet.date)
            nouveaux_totaux.append((ligne, destination, trajet.nb_passagers / trajet.capacite))

        for ligne, destination, taux in nouveaux_totaux:
            cle_ligne_destination = (ligne, destination)
            totaux_ligne[ligne] += taux
            nombres_ligne[ligne] += 1
            totaux_destination[destination] += taux
            nombres_destination[destination] += 1
            totaux_ligne_destination[cle_ligne_destination] += taux
            nombres_ligne_destination[cle_ligne_destination] += 1
        index = fin_journee

    return caracteristiques, cibles, dates


def caracteristiques_prediction(historiques, numero_ligne, destination, date, heure):
    ligne = _cle_ligne(numero_ligne)
    destination_normalisee = _cle_destination(destination)
    taux_ligne = []
    taux_destination = []
    taux_ligne_destination = []

    for trajet in historiques:
        if trajet.date >= date:
            continue
        taux = trajet.nb_passagers / trajet.capacite
        if _cle_ligne(trajet.numero_ligne) == ligne:
            taux_ligne.append(taux)
        if _cle_destination(trajet.destination) == destination_normalisee:
            taux_destination.append(taux)
        if (
            _cle_ligne(trajet.numero_ligne) == ligne
            and _cle_destination(trajet.destination) == destination_normalisee
        ):
            taux_ligne_destination.append(taux)

    return {
        'numero_ligne': numero_ligne,
        'destination': destination,
        'jour_semaine': date.weekday(),
        'heure': heure.hour + heure.minute / 60,
        'moyenne_ligne': sum(taux_ligne) / len(taux_ligne) if taux_ligne else 0.0,
        'moyenne_destination': (
            sum(taux_destination) / len(taux_destination)
            if taux_destination else 0.0
        ),
        'moyenne_ligne_destination': (
            sum(taux_ligne_destination) / len(taux_ligne_destination)
            if taux_ligne_destination else 0.0
        ),
    }


def charger_modele_affluence():
    if not MODEL_PATH.is_file():
        return None
    return joblib.load(MODEL_PATH)
