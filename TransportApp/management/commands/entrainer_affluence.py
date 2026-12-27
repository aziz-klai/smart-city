from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from sklearn.ensemble import RandomForestRegressor
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import Pipeline

from TransportApp.affluence import (
    MODEL_PATH,
    construire_caracteristiques,
)
from TransportApp.models import HistoriqueTrajet


class Command(BaseCommand):
    help = 'Entraîne et enregistre le modèle de prédiction d’affluence.'

    def handle(self, *args, **options):
        historiques = list(
            HistoriqueTrajet.objects.order_by('date', 'heure', 'pk')
        )
        if len(historiques) < 2:
            raise CommandError(
                'Au moins deux trajets historiques sont nécessaires pour entraîner le modèle.'
            )
        if any(trajet.capacite < 1 for trajet in historiques):
            raise CommandError(
                'Chaque trajet historique doit avoir une capacité supérieure ou égale à 1.'
            )

        caracteristiques, cibles, dates = construire_caracteristiques(historiques)
        dates_uniques = sorted(set(dates))
        if len(dates_uniques) < 2:
            raise CommandError(
                'Les trajets doivent couvrir au moins deux dates pour le découpage chronologique.'
            )

        index_test = max(1, int(len(dates_uniques) * 0.8))
        index_test = min(index_test, len(dates_uniques) - 1)
        date_debut_test = dates_uniques[index_test]
        indices_entrainement = [
            index for index, date in enumerate(dates) if date < date_debut_test
        ]
        indices_test = [
            index for index, date in enumerate(dates) if date >= date_debut_test
        ]
        if not indices_entrainement or not indices_test:
            raise CommandError(
                'Impossible de séparer les historiques en périodes d’entraînement et de test.'
            )

        pipeline = Pipeline([
            ('preparation', DictVectorizer()),
            ('modele', RandomForestRegressor(
                n_estimators=100,
                random_state=42,
                n_jobs=-1,
            )),
        ])
        x_entrainement = [caracteristiques[index] for index in indices_entrainement]
        y_entrainement = [cibles[index] for index in indices_entrainement]
        x_test = [caracteristiques[index] for index in indices_test]
        y_test = [cibles[index] for index in indices_test]
        pipeline.fit(x_entrainement, y_entrainement)

        predictions = pipeline.predict(x_test)
        erreur_modele = mean_absolute_error(y_test, predictions)
        moyenne_entrainement = sum(y_entrainement) / len(y_entrainement)
        erreur_moyenne = mean_absolute_error(
            y_test,
            [moyenne_entrainement] * len(y_test),
        )

        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        import joblib

        joblib.dump({
            'pipeline': pipeline,
            'trained_at': timezone.now().isoformat(),
            'training_samples': len(indices_entrainement),
            'test_samples': len(indices_test),
            'test_mae': erreur_modele,
            'baseline_mae': erreur_moyenne,
        }, MODEL_PATH)

        self.stdout.write(self.style.SUCCESS(
            f'MAE du modèle : {erreur_modele:.2%} '
            f'(moyenne simple : {erreur_moyenne:.2%}).'
        ))
        self.stdout.write(
            f'Découpage chronologique : {len(indices_entrainement)} entraînement, '
            f'{len(indices_test)} test.'
        )
