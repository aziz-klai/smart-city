import hashlib
import hmac
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db.models import Q
from django.dispatch import receiver
from django.utils import timezone

from .models import AlerteConnexion, JournalConnexion
from .services.ia import ModeleIAIndisponible
from .services.ia.anomaly import analyser_evenement
from .services.ia.storage import charger_modele


logger = logging.getLogger(__name__)


def pseudonymiser_ip(adresse):
    if not adresse:
        return ''
    cle = settings.SECRET_KEY.encode('utf-8')
    return hmac.new(cle, adresse.encode('utf-8'), hashlib.sha256).hexdigest()


def _navigateur(request):
    if request is None:
        return ''
    agent = request.META.get('HTTP_USER_AGENT', '')
    for motif, nom in (
        (r'Edg/', 'Edge'),
        (r'OPR/', 'Opera'),
        (r'Firefox/', 'Firefox'),
        (r'Chrome/', 'Chrome'),
        (r'Safari/', 'Safari'),
    ):
        if re.search(motif, agent, re.IGNORECASE):
            return nom
    return 'Autre' if agent else ''


def _adresse_pseudonymisee(request):
    if request is None:
        return ''
    return pseudonymiser_ip(request.META.get('REMOTE_ADDR', ''))


def _echecs_recents(utilisateur, adresse_ip, maintenant):
    recents = JournalConnexion.objects.filter(
        succes=False,
        date_heure__gte=maintenant - timedelta(hours=24),
        date_heure__lt=maintenant,
    )
    if utilisateur is not None:
        recents = recents.filter(utilisateur=utilisateur)
    elif adresse_ip:
        recents = recents.filter(adresse_ip_pseudonymisee=adresse_ip)
    else:
        return 0
    return min(recents.count(), 32767)


def _enregistrer_tentative(utilisateur, reussie, request):
    maintenant = timezone.now()
    adresse_ip = _adresse_pseudonymisee(request)
    connexion = JournalConnexion.objects.create(
        utilisateur=utilisateur,
        date_heure=maintenant,
        succes=reussie,
        adresse_ip_pseudonymisee=adresse_ip,
        navigateur=_navigateur(request),
        echecs_recents=_echecs_recents(utilisateur, adresse_ip, maintenant),
    )
    _analyser_tentative(connexion)
    return connexion


def _analyser_tentative(connexion):
    source = 'reel'
    try:
        try:
            bundle = charger_modele('anomalie', 'reel')
        except ModeleIAIndisponible:
            source = 'demo'
            bundle = charger_modele('anomalie', 'demo')

        historique = []
        if connexion.utilisateur_id:
            historique = [
                {
                    'date_heure': entree.date_heure,
                    'succes': entree.succes,
                    'navigateur': entree.navigateur,
                    'ip_pseudonym': entree.adresse_ip_pseudonymisee,
                    'echecs_recents': entree.echecs_recents,
                }
                for entree in JournalConnexion.objects.filter(
                    utilisateur_id=connexion.utilisateur_id,
                    date_heure__lt=connexion.date_heure,
                ).order_by('-date_heure')[:500]
            ]
            historique.reverse()

        resultat = analyser_evenement(
            bundle,
            {
                'profil_id': str(connexion.utilisateur_id or 'inconnu'),
                'date_heure': connexion.date_heure,
                'succes': connexion.succes,
                'navigateur': connexion.navigateur,
                'ip_pseudonym': connexion.adresse_ip_pseudonymisee,
                'echecs_recents': connexion.echecs_recents,
            },
            historique,
        )
        connexion.source_modele = source
        connexion.anomalie_detectee = resultat['anomalie']
        connexion.score_anomalie = resultat['score']
        connexion.indices_anomalie = resultat['indices']
        connexion.save(update_fields=(
            'source_modele',
            'anomalie_detectee',
            'score_anomalie',
            'indices_anomalie',
        ))
        if resultat['anomalie']:
            AlerteConnexion.objects.create(
                connexion=connexion,
                utilisateur=connexion.utilisateur,
                niveau_risque=resultat['niveau_risque'],
                indices=resultat['indices'],
            )
    except (
        ModeleIAIndisponible,
        OSError,
        ImportError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        RuntimeError,
    ):
        logger.exception(
            'Analyse IA indisponible pour la tentative de connexion %s; '
            'l’authentification est conservée.',
            connexion.pk,
        )


@receiver(user_logged_in)
def enregistrer_connexion_reussie(sender, request, user, **kwargs):
    _enregistrer_tentative(user, True, request)


@receiver(user_login_failed)
def enregistrer_connexion_echouee(sender, credentials, request=None, **kwargs):
    identifiant = credentials.get('username', '')
    utilisateur = None
    if isinstance(identifiant, str) and identifiant:
        utilisateur = get_user_model().objects.filter(
            email__iexact=identifiant.strip()[:254]
        ).first()
    _enregistrer_tentative(
        utilisateur,
        False,
        request,
    )
