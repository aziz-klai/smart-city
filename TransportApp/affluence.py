from pathlib import Path
import pickle

import joblib
import pandas as pd

from .models import Transport


MODEL_PATH = Path(__file__).resolve().parent / 'ml' / 'modele_affluence.pkl'

JOURS = {
    'lundi': 'Monday',
    'mardi': 'Tuesday',
    'mercredi': 'Wednesday',
    'jeudi': 'Thursday',
    'vendredi': 'Friday',
    'samedi': 'Saturday',
    'dimanche': 'Sunday',
}
RESEAU = {
    'Bus': 'OTOYOL',
    'Minibus': 'OTOYOL',
    'Trolleybus': 'OTOYOL',
    'Taxi collectif': 'OTOYOL',
    'Tramway': 'RAYLI',
    'Métro': 'RAYLI',
    'Train': 'RAYLI',
    'Autre': 'OTOYOL',
}


class ErreurModeleAffluence(Exception):
    pass


def charger_modele_affluence():
    if not MODEL_PATH.is_file():
        return None
    try:
        paquet = joblib.load(MODEL_PATH)
    except (
        AttributeError,
        EOFError,
        ImportError,
        ModuleNotFoundError,
        OSError,
        pickle.UnpicklingError,
        TypeError,
        ValueError,
    ) as erreur:
        raise ErreurModeleAffluence(
            'Le fichier du modèle de prédiction est illisible ou incompatible.'
        ) from erreur
    if (
        not isinstance(paquet, dict)
        or not {'pipeline', 'nom', 'variables', 'version_sklearn'}.issubset(paquet)
        or not callable(getattr(paquet.get('pipeline'), 'predict', None))
        or not callable(getattr(paquet.get('pipeline'), 'predict_proba', None))
    ):
        raise ErreurModeleAffluence(
            'Le fichier du modèle de prédiction ne contient pas les données attendues.'
        )
    return paquet


def predire_affluence(modele, transport):
    if not transport.heure_depart or not transport.liste_jours:
        raise ErreurModeleAffluence(
            'Ce transport ne possède pas d’heure de départ ou de jour de circulation.'
        )
    road_type = RESEAU.get(transport.type_vehicule)
    if not road_type:
        raise ErreurModeleAffluence(
            'Le type de véhicule de ce transport ne peut pas être traité par le modèle.'
        )
    jours = []
    for jour in transport.liste_jours:
        if jour not in JOURS:
            raise ErreurModeleAffluence(
                'Les jours de circulation de ce transport sont invalides.'
            )
        jours.append({
            'day_of_week': JOURS[jour],
            'hour': transport.heure_depart.hour,
            'road_type': road_type,
        })
    donnees = pd.DataFrame(
        jours,
        columns=['day_of_week', 'hour', 'road_type'],
    )
    pipeline = modele['pipeline']
    try:
        niveaux = pipeline.predict(donnees)
        probabilites = pipeline.predict_proba(donnees)
        classes = list(pipeline.classes_)
        predictions = []
        for index, niveau in enumerate(niveaux):
            if niveau not in classes:
                raise ErreurModeleAffluence(
                    'Le modèle a renvoyé un niveau d’affluence inconnu.'
                )
            classe = {
                'Faible': 'faible',
                'Moyenne': 'moyenne',
                'Forte': 'forte',
            }.get(str(niveau))
            if not classe:
                raise ErreurModeleAffluence(
                    'Le modèle a renvoyé un niveau d’affluence inattendu.'
                )
            confiance = float(probabilites[index][classes.index(niveau)])
            predictions.append({
                'jour': jours[index]['day_of_week'],
                'libelle_jour': dict(Transport.JOUR_CIRCULATION_CHOICES)[
                    transport.liste_jours[index]
                ],
                'niveau': str(niveau),
                'classe': classe,
                'confiance': confiance,
                'confiance_pourcentage': confiance * 100,
            })
    except ErreurModeleAffluence:
        raise
    except (
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        ValueError,
    ) as erreur:
        raise ErreurModeleAffluence(
            'La prédiction a échoué : vérifiez le modèle et les données du transport.'
        ) from erreur
    return predictions
