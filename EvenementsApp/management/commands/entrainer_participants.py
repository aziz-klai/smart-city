import random
from datetime import datetime, timedelta

import joblib
from django.core.management.base import BaseCommand
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

from EvenementsApp.ia import FICHIER, TYPES, variables
from EvenementsApp.models import Evenement

# Lieux et taux de remplissage utilisés pour simuler l'historique
LIEUX = ['Centre culturel', 'Stade municipal', 'Hotel de ville', 'Bibliotheque', 'Place centrale']
TAUX = {'cul': .65, 's': .75, 'conf': .55, 'r': .85, 'f': .9, 'a': .5}


class Command(BaseCommand):
    help = "Entraîne le modèle IA qui prédit le nombre de participants d'un événement."

    def handle(self, *args, **kwargs):
        random.seed(42)

        # 1) Vrais événements terminés dont on connaît le nombre de participants
        hist = [
            (e.type, e.date_heure, e.lieu, e.capacite, e.nb_participants)
            for e in Evenement.objects.filter(statut='t', nb_participants__isnull=False)
        ]
        self.stdout.write(f"Événements réels utilisés : {len(hist)}")

        # 2) Historique simulé (400 événements)
        for _ in range(400):
            t = random.choice(TYPES)
            dt = datetime(2023, 1, 1) + timedelta(
                days=random.randint(0, 1000), hours=random.choice([9, 14, 18, 20]))
            cap = random.choice([50, 100, 200, 500, 1000])
            taux = (TAUX[t] + .1 * (dt.weekday() >= 5)
                    + .08 * (dt.month in (6, 7, 8)) + .05 * (dt.hour >= 18))
            participants = int(cap * min(taux, 1) * random.uniform(.75, 1.05))
            hist.append((t, dt, random.choice(LIEUX), cap, participants))

        # 3) Transformer en nombres
        lieux = sorted({h[2] for h in hist})
        moy = {
            t: sum(p / c for tt, _, _, c, p in hist if tt == t) / max(1, sum(h[0] == t for h in hist))
            for t in TYPES
        }
        X = [variables(t, dt, l, c, lieux, moy[t]) for t, dt, l, c, _ in hist]
        y = [h[4] for h in hist]

        # 4) Apprentissage (80 %) / test (20 %)
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)
        modele = RandomForestRegressor(n_estimators=200, random_state=42).fit(Xtr, ytr)

        # 5) Évaluation
        p = modele.predict(Xte)
        self.stdout.write(
            f"Erreur moyenne : {mean_absolute_error(yte, p):.0f} participants — "
            f"R² : {r2_score(yte, p):.2f}")

        # 6) Sauvegarde
        joblib.dump({'modele': modele, 'lieux': lieux}, FICHIER)
        self.stdout.write(self.style.SUCCESS(f"Modèle enregistré dans {FICHIER}"))