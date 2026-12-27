import calendar
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from TransportApp.models import HistoriqueTrajet, Transport


JOURS_SEMAINE = [jour for jour, _ in Transport.JOUR_CIRCULATION_CHOICES]
GRAINE_SIMULATION = 20261227


def _il_y_a_six_mois(date):
    mois_indexe = date.year * 12 + date.month - 1 - 6
    annee, mois_zero_indexe = divmod(mois_indexe, 12)
    mois = mois_zero_indexe + 1
    jour = min(date.day, calendar.monthrange(annee, mois)[1])
    return date.replace(year=annee, month=mois, day=jour)


class Command(BaseCommand):
    help = 'Génère six mois d’historiques de trajets simulés.'

    def handle(self, *args, **options):
        aujourd_hui = timezone.localdate()
        date_debut = _il_y_a_six_mois(aujourd_hui)
        generateur = random.Random(GRAINE_SIMULATION)
        crees = 0
        actualises = 0
        ignores = 0

        transports = Transport.objects.exclude(etat='hors_service').order_by('pk')
        for transport in transports:
            if (
                not transport.liste_jours
                or not transport.heure_depart
                or not transport.capacite
                or transport.capacite < 1
            ):
                ignores += 1
                continue

            jours_transport = set(transport.liste_jours)
            date_trajet = date_debut
            while date_trajet <= aujourd_hui:
                jour = JOURS_SEMAINE[date_trajet.weekday()]
                if jour in jours_transport:
                    heure = transport.heure_depart
                    heure_de_pointe = (
                        7 <= heure.hour < 9
                        or 16 <= heure.hour < 19
                    )
                    taux = 0.42
                    if heure_de_pointe:
                        taux += 0.24
                    if date_trajet.weekday() >= 5:
                        taux -= 0.12
                    taux += generateur.uniform(-0.15, 0.15)
                    taux = min(0.98, max(0.05, taux))
                    nb_passagers = round(transport.capacite * taux)

                    _, created = HistoriqueTrajet.objects.update_or_create(
                        transport=transport,
                        date=date_trajet,
                        heure=heure,
                        defaults={
                            'numero_ligne': transport.numeroLigne,
                            'destination': transport.destination,
                            'nb_passagers': nb_passagers,
                            'capacite': transport.capacite,
                        },
                    )
                    if created:
                        crees += 1
                    else:
                        actualises += 1
                date_trajet += timedelta(days=1)

        self.stdout.write(self.style.SUCCESS(
            f'Historique simulé : {crees} trajet(s) créé(s), '
            f'{actualises} actualisé(s).'
        ))
        if ignores:
            self.stdout.write(self.style.WARNING(
                f'{ignores} transport(s) ignoré(s) : jours, heure ou capacité manquants.'
            ))
