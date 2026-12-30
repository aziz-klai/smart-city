from collections import Counter, defaultdict

from .calendrier import TUNIS
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score


MIN_TENTATIVES = 30

CARACTERISTIQUES_ANOMALIE = (
    'ecart_horaire',
    'echecs_recents',
    'nouveau_navigateur',
    'nouvelle_ip',
    'historique_suffisant',
    'nombre_connexions_passees',
    'dimanche',
)


def _distance_horaire(heures, heure):
    if not heures:
        return 0
    frequences = Counter(heures)
    heure_habituelle = frequences.most_common(1)[0][0]
    return min(abs(heure - heure_habituelle), 24 - abs(heure - heure_habituelle))


def construire_caracteristiques(evenements):
    historiques = defaultdict(lambda: {'heures': [], 'navigateurs': set(), 'ips': set(), 'total': 0})
    resultat = []
    for evenement in sorted(evenements, key=lambda item: item['date_heure']):
        local = evenement['date_heure'].astimezone(TUNIS)
        profil = evenement.get('profil_id') or evenement.get('utilisateur_id') or 'inconnu'
        historique = historiques[profil]
        suffisant = historique['total'] >= 5
        navigateur = evenement.get('navigateur', '') or ''
        ip = evenement.get('ip_pseudonym', '') or ''
        resultat.append([
            _distance_horaire(historique['heures'], local.hour)
            if len(historique['heures']) >= 3 else 0,
            int(evenement.get('echecs_recents', 0)),
            int(bool(suffisant and navigateur and navigateur not in historique['navigateurs'])),
            int(bool(suffisant and ip and ip not in historique['ips'])),
            int(suffisant),
            historique['total'],
            int(local.weekday() == 6),
        ])
        historique['total'] += 1
        if evenement.get('succes'):
            historique['heures'].append(local.hour)
        if navigateur:
            historique['navigateurs'].add(navigateur)
        if ip:
            historique['ips'].add(ip)
    return resultat


def _modele():
    return IsolationForest(
        n_estimators=200,
        contamination=0.03,
        random_state=42,
        n_jobs=1,
    )


def entrainer_detection(evenements, evaluer=True):
    evenements = sorted(evenements, key=lambda item: item['date_heure'])
    caracteristiques = construire_caracteristiques(evenements)
    if len(caracteristiques) < MIN_TENTATIVES:
        raise ValueError('Au moins 30 tentatives sont nécessaires pour entraîner IsolationForest.')

    metriques = None
    if evaluer:
        limite = max(20, int(len(caracteristiques) * 0.7))
        if limite >= len(caracteristiques):
            limite = len(caracteristiques) - 1
        # Garder toute la journée de coupure du même côté, y compris les rafales.
        jour = evenements[limite]['date_heure'].astimezone(TUNIS).date()
        while limite > 0 and evenements[limite - 1]['date_heure'].astimezone(TUNIS).date() == jour:
            limite -= 1
        if not limite:
            raise ValueError('Plusieurs journées sont nécessaires pour évaluer la détection.')
        modele_test = _modele()
        modele_test.fit(caracteristiques[:limite])
        predictions = [
            int(prediction == -1)
            for prediction in modele_test.predict(caracteristiques[limite:])
        ]
        reels = [
            int(bool(evenement.get('anomalie_simulee', False)))
            for evenement in evenements[limite:]
        ]
        matrice = confusion_matrix(reels, predictions, labels=(0, 1)).tolist()
        metriques = {
            'precision': float(precision_score(reels, predictions, zero_division=0)),
            'rappel': float(recall_score(reels, predictions, zero_division=0)),
            'f1': float(f1_score(reels, predictions, zero_division=0)),
            'matrice_confusion': matrice,
            'echantillons_test': len(reels),
            'anomalies_test': sum(reels),
        }

    modele_final = _modele()
    modele_final.fit(caracteristiques)
    return {
        'modele': modele_final,
        'metriques': metriques,
    }


def analyser_evenement(bundle, evenement, historique):
    evenements = [
        {
            'profil_id': evenement['profil_id'],
            'date_heure': entree['date_heure'],
            'succes': entree['succes'],
            'navigateur': entree['navigateur'],
            'ip_pseudonym': entree['ip_pseudonym'],
            'echecs_recents': entree['echecs_recents'],
        }
        for entree in historique if entree['date_heure'] < evenement['date_heure']
    ]
    courant = {
        **evenement,
        'profil_id': evenement['profil_id'],
    }
    caracteristiques = construire_caracteristiques([*evenements, courant])[-1]
    suffisant = bool(caracteristiques[4])
    # Compatibilité des modèles réels entraînés avant l'ajout du dimanche.
    entree = caracteristiques[:6] if getattr(bundle['modele'], 'n_features_in_', None) == 6 else caracteristiques
    score = float(bundle['modele'].decision_function([entree])[0])
    prediction_modele = int(bundle['modele'].predict([entree])[0]) == -1
    indices = ['Dimanche, jour de fermeture administrative.'] if caracteristiques[6] else []
    if caracteristiques[0] >= 4:
        indices.append(f'Horaire inhabituel : écart de {caracteristiques[0]} h par rapport au profil.')
    if caracteristiques[1] >= 3:
        indices.append(f'{caracteristiques[1]} échecs récents.')
    if caracteristiques[2]:
        indices.append('Navigateur jamais observé pour ce profil.')
    if caracteristiques[3]:
        indices.append('Adresse IP jamais observée pour ce profil.')

    signaux_independants = (
        caracteristiques[0] >= 4
        or caracteristiques[1] >= 3
        or caracteristiques[2]
        or caracteristiques[3]
    )
    anomalie = suffisant and prediction_modele and signaux_independants
    if not suffisant:
        indices = ['Historique insuffisant pour établir les habitudes de connexion.']
    niveau = (
        'eleve'
        if caracteristiques[1] >= 5 or (
            caracteristiques[0] >= 4
            and caracteristiques[1] >= 3
            and caracteristiques[2]
            and caracteristiques[3]
        )
        else 'modere'
    )
    return {
        'anomalie': anomalie,
        'prediction_modele': prediction_modele,
        'score': score,
        'indices': indices,
        'niveau_risque': niveau,
        'historique_suffisant': suffisant,
    }
