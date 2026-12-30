import json

from django.core.management.base import BaseCommand, CommandError

from utilisateurs.models import JournalConnexion
from utilisateurs.services.ia.anomaly import MIN_TENTATIVES, entrainer_detection
from utilisateurs.services.ia.demo import charger_evenements_demo

from utilisateurs.services.ia.storage import enregistrer_modele


def charger_evenements_reels():
    return [
        {
            'profil_id': str(utilisateur_id or f'inconnu-{connexion_id}'),
            'utilisateur_id': utilisateur_id,
            'date_heure': date_heure,
            'succes': succes,
            'ip_pseudonym': ip,
            'navigateur': navigateur,
            'echecs_recents': echecs,
        }
        for (
            connexion_id,
            utilisateur_id,
            date_heure,
            succes,
            ip,
            navigateur,
            echecs,
        ) in JournalConnexion.objects.order_by('date_heure').values_list(
            'pk',
            'utilisateur_id',
            'date_heure',
            'succes',
            'adresse_ip_pseudonymisee',
            'navigateur',
            'echecs_recents',
        )
    ]


class Command(BaseCommand):
    help = 'Entraîne uniquement IsolationForest.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Vérifie la source et le seuil sans entraîner ni sauvegarder.')
        parser.add_argument('--si-possible', action='store_true',
                            help='Ignore une échéance réelle si le seuil minimal manque.')
        parser.add_argument(
            '--source',
            choices=('demo', 'reel'),
            default='demo',
            help='Source exclusive des données; reel permet le réentraînement périodique.',
        )

    def handle(self, *args, **options):
        source = options['source']
        if source == 'reel' and (options['dry_run'] or options['si_possible']):
            total = JournalConnexion.objects.count()
            if options['dry_run'] or total < MIN_TENTATIVES:
                etat = 'seuil atteint' if total >= MIN_TENTATIVES else 'historique insuffisant'
                self.stdout.write(f'IsolationForest : {total} tentatives réelles, minimum {MIN_TENTATIVES}, '
                                  f'{etat}. Aucun entraînement ni enregistrement.')
                return
        try:
            evenements = (
                charger_evenements_demo()
                if source == 'demo'
                else charger_evenements_reels()
            )
        except FileNotFoundError as exc:
            raise CommandError(
                'Dataset absent; exécutez generer_connexions_demo avant.'
            ) from exc
        if options['dry_run']:
            self.stdout.write(f'{len(evenements)} tentatives de démonstration. Aucun entraînement ni enregistrement.')
            return
        try:
            detection = entrainer_detection(evenements, evaluer=source == 'demo')
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        detection.update(source=source, nombre_entrainement=len(evenements))
        enregistrer_modele('anomalie', source, detection)
        self.stdout.write(self.style.SUCCESS(f'IsolationForest entraîné sur {len(evenements)} tentatives ({source}).'))
        if detection['metriques'] is None:
            self.stdout.write(
                'Detection : entrainement non supervise termine; '
                'metriques non calculees sans etiquettes de reference.'
            )
        else:
            self.stdout.write(
                'Detection (etiquettes reservees a l evaluation) : '
                + json.dumps(detection['metriques'], ensure_ascii=False, sort_keys=True)
            )
        self.stdout.write(f'utilisateurs/.modeles_ia/{source}_anomalie.joblib')
