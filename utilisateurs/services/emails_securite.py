import logging
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from .gmail import GmailError

pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='smartcity-mail')
logger = logging.getLogger(__name__)


def _envoyer(adresse, sujet, contexte):
    try:
        texte = render_to_string('emails/securite.txt', contexte).strip()
        message = EmailMultiAlternatives('Smart City – ' + sujet, texte, to=[adresse])
        message.attach_alternative(render_to_string('emails/securite.html', contexte), 'text/html')
        message.send()
    except GmailError as erreur:
        logger.error('Gmail : %s', erreur)
    except Exception as erreur:
        logger.error('Échec de livraison du courriel Smart City (%s)', type(erreur).__name__)


def _expedier(user, sujet, **contexte):
    contexte['prenom'] = user.prenom
    if settings.EMAIL_BACKEND == 'django.core.mail.backends.locmem.EmailBackend':
        _envoyer(user.email, sujet, contexte)
    elif settings.EMAIL_BACKEND == settings.GMAIL_BACKEND or (
            settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD):
        pool.submit(_envoyer, user.email, sujet, contexte)
    else:
        logger.error('Configuration SMTP incomplète')


def envoyer_code(user, code):
    _expedier(user, 'Réinitialisation du mot de passe', code=code)


def notifier(user):
    instant = timezone.localtime(timezone.now(), ZoneInfo('Africa/Tunis'))
    _expedier(user, 'Mot de passe modifié', date=instant.strftime('%d/%m/%Y'),
              heure=instant.strftime('%H:%M'))
