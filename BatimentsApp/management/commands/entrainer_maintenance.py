import joblib
import numpy as np
from django.core.management.base import BaseCommand
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split

from BatimentsApp.ia import FICHIER, TYPES, VARIABLES, vecteur

# Effet supposé du type de bâtiment sur les pannes (usage plus ou moins intensif)
EFFET_TYPE = {'hv': 0, 'bib': -.2, 'cc': .1, 'cs': .4, 'sm': .1, 'adm': 0, 'a': 0}


class Command(BaseCommand):
    help = "Entraîne le modèle IA qui estime le risque de panne des bâtiments."

    def handle(self, *args, **kwargs):
        alea = np.random.default_rng(42)

        # 1) Parc simulé : la municipalité n'a pas encore d'historique réel suffisant
        profils, pannes_futures = [], []
        for _ in range(6000):
            age = float(alea.uniform(0, 90))
            etat = int(np.clip(round(age / 45 + alea.normal(0, .7)), 0, 2))
            profil = {
                'type': str(alea.choice(TYPES)),
                'age': age,
                'etat': etat,
                'capacite': int(alea.choice([20, 50, 100, 200, 400, 800, 1500])),
                'pannes': int(min(6, alea.poisson(.3 + .7 * etat))),
                'sans_entretien': min(age, float(alea.exponential(6))),
            }
            # Hypothèse : chaque facteur augmente la probabilité de panne
            logit = (-3.6 + .025 * age + 1.0 * etat + .5 * profil['pannes']
                     + .11 * min(profil['sans_entretien'], 20)
                     + .0003 * profil['capacite'] + EFFET_TYPE[profil['type']])
            profils.append(profil)
            pannes_futures.append(int(alea.random() < 1 / (1 + np.exp(-logit))))

        # 2) Apprentissage (80 %) / test (20 %)
        X = np.array([vecteur(p) for p in profils])
        y = np.array(pannes_futures)
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, random_state=42, stratify=y)
        # Les contraintes garantissent qu'un bâtiment plus vieux, plus abîmé ou
        # moins entretenu n'obtient jamais un risque plus faible.
        contraintes = [1] * len(VARIABLES) + [0] * len(TYPES)
        modele = RandomForestClassifier(
            n_estimators=200, max_depth=8, min_samples_leaf=15,
            monotonic_cst=contraintes, random_state=42,
        ).fit(Xtr, ytr)

        # 3) Évaluation sur des bâtiments jamais vus
        proba = modele.predict_proba(Xte)[:, 1]
        mesures = {
            'auc': round(float(roc_auc_score(yte, proba)), 2),
            'precision': round(float(accuracy_score(yte, proba >= .5)) * 100),
            'reference': round(float(max(yte.mean(), 1 - yte.mean())) * 100),
            'nombre': len(profils),
        }
        self.stdout.write(
            f"AUC : {mesures['auc']} - bonnes réponses : {mesures['precision']} % "
            f"(sans IA : {mesures['reference']} %)")

        # 4) Sauvegarde
        joblib.dump({'modele': modele, 'mesures': mesures}, FICHIER, compress=3)
        self.stdout.write(self.style.SUCCESS(f"Modèle enregistré dans {FICHIER}"))
