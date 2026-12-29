import hmac
import secrets
import time
from functools import wraps
from datetime import timedelta

from django.conf import settings
from django.db import OperationalError, connection, transaction
from django.utils import timezone

from ..models import DemandeOTP, Recuperation, Utilisateur
from .emails_securite import envoyer_code, notifier


def reprise_sqlite(operation):
    """Rejouer la transaction entière en cas de verrou SQLite transitoire."""
    @wraps(operation)
    def appel(*args, **kwargs):
        for delai in (0.01, 0.02, 0.04, 0.08, None):
            try:
                return operation(*args, **kwargs)
            except OperationalError as erreur:
                if connection.vendor != 'sqlite' or 'locked' not in str(erreur).lower():
                    raise
                if delai is None:
                    return False
                time.sleep(delai)
    return appel


def empreinte(valeur):
    return hmac.digest(settings.OTP_SECRET.encode(), valeur.encode(), 'sha256').hex()


def signature(user, session, valeur):
    return empreinte(f'{user.pk}:{user.email}:{user.password}:{session}:{valeur}')


@reprise_sqlite
@transaction.atomic
def demander(email, ip, session):
    if not settings.OTP_SECRET:
        import logging
        logging.getLogger(__name__).error('OTP_SECRET absent de la configuration')
        return
    now = timezone.now()
    # Première écriture avant lecture des quotas pour sérialiser sur SQLite.
    demande = DemandeOTP.objects.create(ip=empreinte(ip), date=now)
    demandes = DemandeOTP.objects.exclude(pk=demande.pk)
    demandes.filter(date__lte=now - timedelta(hours=1)).delete()
    if demandes.filter(ip=demande.ip).count() >= settings.OTP_MAX_IP:
        demande.delete()
        return
    comptes = list(Utilisateur.objects.filter(email__iexact=email, is_active=True)[:2])
    if len(comptes) != 1:
        return
    user = comptes[0]
    compte = empreinte(str(user.pk))
    historique = demandes.filter(compte=compte)
    if historique.count() >= settings.OTP_MAX_COMPTE or historique.filter(
        date__gt=now - timedelta(seconds=settings.OTP_RENVOI)
    ).exists():
        return
    demande.compte = compte
    demande.save(update_fields=['compte'])
    code = f'{secrets.randbelow(1000000):06d}'
    Recuperation.objects.update_or_create(utilisateur=user, defaults={
        'session': empreinte(session), 'empreinte': signature(user, session, code),
        'expiration': now + timedelta(seconds=settings.OTP_DUREE),
        'essais': 0, 'autorisation': '',
    })
    transaction.on_commit(lambda: envoyer_code(user, code))


@reprise_sqlite
@transaction.atomic
def verifier(session, code):
    from django.db.models import F

    now = timezone.now()
    actif = Recuperation.objects.filter(
        session=empreinte(session), expiration__gt=now, autorisation='',
        essais__lt=settings.OTP_ESSAIS,
    )
    if not actif.update(essais=F('essais') + 1):
        return None
    ligne = Recuperation.objects.select_related('utilisateur').get(session=empreinte(session))
    user = ligne.utilisateur
    if not user.is_active or not hmac.compare_digest(ligne.empreinte, signature(user, session, code)):
        return None
    jeton = secrets.token_urlsafe(32)
    ligne.empreinte = ''
    ligne.autorisation = signature(user, session, jeton)
    ligne.expiration = now + timedelta(seconds=settings.OTP_AUTORISATION)
    ligne.save()
    return jeton


def autorise(session, jeton):
    if not session or not jeton or not settings.OTP_SECRET:
        return None
    ligne = Recuperation.objects.select_related('utilisateur').filter(
        session=empreinte(session), expiration__gt=timezone.now(),
        utilisateur__is_active=True, empreinte='',
    ).first()
    if ligne and hmac.compare_digest(ligne.autorisation, signature(ligne.utilisateur, session, jeton)):
        return ligne.utilisateur


def apres_changement(user):
    Recuperation.objects.filter(utilisateur=user).delete()
    transaction.on_commit(lambda: notifier(user))


@reprise_sqlite
@transaction.atomic
def terminer(form, session, jeton):
    user = form.user
    if not Recuperation.objects.filter(
        utilisateur=user, session=empreinte(session), expiration__gt=timezone.now(),
        autorisation=signature(user, session, jeton),
    ).update(autorisation=''):
        return False
    if not Utilisateur.objects.filter(pk=user.pk, password=user.password,
                                      email=user.email, is_active=True).exists():
        return False
    form.save(commit=False)
    user.save(update_fields=['password'])
    apres_changement(user)
    return True
