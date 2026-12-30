import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import SetPasswordForm
from django.forms import EmailField, ValidationError
from django.shortcuts import redirect, render
from django.utils import translation
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST, require_http_methods

from .services import recuperation as service


def _demande(request, email):
    precedent = request.session.get('otp', {})
    if (precedent.get('email', '').lower() == email.lower()
            and time.time() - precedent['debut'] < settings.OTP_RENVOI):
        return redirect('utilisateurs:verification_otp')
    session = secrets.token_urlsafe(32)
    request.session['otp'] = {'email': email, 'session': session, 'debut': time.time()}
    service.demander(email, request.META.get('REMOTE_ADDR', ''), session)
    return redirect('utilisateurs:verification_otp')


@never_cache
@require_http_methods(['GET', 'POST'])
def oubli(request):
    erreur = ''
    if request.method == 'POST':
        try:
            email = EmailField(max_length=254).clean(request.POST.get('email'))
        except ValidationError:
            erreur = 'Saisissez une adresse email valide.'
        else:
            return _demande(request, email)
    return render(request, 'comptes/recuperation.html', {
        'etape': 1, 'titre': 'Mot de passe oublié ?', 'erreur': erreur,
        'email': request.session.get('otp', {}).get('email', ''),
    })


@never_cache
@require_POST
def renvoi(request):
    etat = request.session.get('otp')
    if not etat or 'jeton' in etat:
        return redirect('utilisateurs:oubli')
    if time.time() - etat['debut'] < settings.OTP_RENVOI:
        return redirect('utilisateurs:verification_otp')
    return _demande(request, etat['email'])


@never_cache
@sensitive_post_parameters()
@require_http_methods(['GET', 'POST'])
def verification(request):
    etat = request.session.get('otp')
    if not etat or 'jeton' in etat:
        return redirect('utilisateurs:oubli')
    erreur = ''
    if request.method == 'POST':
        chiffres = request.POST.getlist('chiffre')
        code = ''.join(chiffres)
        if len(chiffres) == 6 and len(code) == 6 and code.isascii() and code.isdigit():
            jeton = service.verifier(etat['session'], code)
            if jeton:
                request.session.cycle_key()
                request.session['otp'] = {'session': etat['session'], 'jeton': jeton}
                return redirect('utilisateurs:nouveau_mot_de_passe')
        erreur = 'Code incorrect ou expiré. Vérifiez le code ou demandez un nouvel envoi.'
    return render(request, 'comptes/recuperation.html', {
        'etape': 2, 'titre': 'Vérification du code', 'erreur': erreur,
        'fin': int((etat['debut'] + settings.OTP_DUREE) * 1000),
        'renvoi': int((etat['debut'] + settings.OTP_RENVOI) * 1000),
        'maintenant': int(time.time() * 1000),
    })


@never_cache
@sensitive_post_parameters()
@require_http_methods(['GET', 'POST'])
@translation.override('fr')
def nouveau(request):
    etat = request.session.get('otp', {})
    session, jeton = etat.get('session'), etat.get('jeton')
    user = service.autorise(session, jeton)
    if not user:
        return redirect('utilisateurs:oubli')
    form = SetPasswordForm(user, request.POST if request.method == 'POST' else None)
    if form.is_valid():
        if not service.terminer(form, session, jeton):
            return redirect('utilisateurs:oubli')
        request.session.flush()
        messages.success(request, 'Votre mot de passe a été réinitialisé. Vous pouvez vous connecter.')
        return redirect('utilisateurs:connexion')
    return render(request, 'comptes/recuperation.html', {
        'etape': 3, 'titre': 'Nouveau mot de passe', 'form': form,
    })
