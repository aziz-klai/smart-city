import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core import mail
from django.db import connections
from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Utilisateur, Recuperation, JournalConnexion
from .services import recuperation as service


def url(nom):
    return reverse('utilisateurs:' + nom)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   OTP_SECRET=secrets.token_urlsafe(48),
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class RecuperationTests(TransactionTestCase):
    def setUp(self):
        self.ancien = secrets.token_urlsafe(20)
        self.nouveau = secrets.token_urlsafe(20)
        self.user = Utilisateur.objects.create_user(
            'agent@example.org', self.ancien, prenom='Amel', nom='Test')
        self.data = dict(new_password1=self.nouveau, new_password2=self.nouveau)

    def demande(self, email=None):
        return self.client.post(url('oubli'), {'email': email or self.user.email}, follow=True)

    def code(self):
        return re.search(r'(?m)^([0-9]{6})$', mail.outbox[-1].body)[1]

    def verifier(self, code):
        return self.client.post(url('verification_otp'), {'chiffre': list(code)})

    def valider(self):
        self.demande()
        self.assertRedirects(self.verifier(self.code()), url('nouveau_mot_de_passe'))

    def test_reponses(self):
        self.assertContains(self.client.get(url('connexion')), url('oubli'))
        self.assertContains(self.client.get(url('oubli')), 'Envoyer le code')
        Utilisateur.objects.create_user('inactif@example.org', is_active=False)
        for email in ['inconnu@example.org', 'inactif@example.org', self.user.email]:
            r = self.demande(email)
            self.assertContains(r, 'Si un compte actif')
            self.assertContains(r, 'name="chiffre"', count=6)
            self.assertEqual(len(mail.outbox), int(email == self.user.email))
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertEqual(mail.outbox[0].subject, 'Smart City – Réinitialisation du mot de passe')
        self.assertIn(self.code(), mail.outbox[0].alternatives[0].content)
        self.assertNotEqual(self.code(), Recuperation.objects.get().empreinte)

    def test_essais(self):
        self.demande()
        faux = '000000' if self.code() != '000000' else '111111'
        for _ in range(5):
            self.assertContains(self.verifier(faux), 'Code incorrect')
        self.assertContains(self.verifier(self.code()), 'Code incorrect')
        self.assertEqual(Recuperation.objects.get().essais, 5)
        self.assertFalse(JournalConnexion.objects.exists())

    def test_expiration(self):
        instant = timezone.now()
        with patch.object(service.timezone, 'now', return_value=instant):
            self.demande()
        self.assertEqual(Recuperation.objects.get().expiration, instant + timedelta(minutes=5))
        with patch.object(service.timezone, 'now', return_value=instant + timedelta(minutes=5)):
            self.assertContains(self.verifier(self.code()), 'expiré')

    @patch('utilisateurs.services.recuperation.secrets.randbelow', side_effect=[123, 456])
    def test_renvoi(self, tirage):
        self.demande()
        self.client.post(url('renvoyer_otp'))
        self.assertEqual(len(mail.outbox), 1)
        debut = self.client.session['otp']['debut']
        with patch('time.time', return_value=debut + 31), patch.object(
                service.timezone, 'now', return_value=timezone.now() + timedelta(seconds=31)):
            self.client.post(url('renvoyer_otp'))
        self.assertEqual(len(mail.outbox), 2)
        self.assertContains(self.verifier('000123'), 'incorrect')
        self.assertRedirects(self.verifier('000456'), url('nouveau_mot_de_passe'))

    def test_quota_compte(self):
        instant = timezone.now()
        for i in range(6):
            with patch.object(service.timezone, 'now', return_value=instant + timedelta(seconds=30*i)):
                service.demander(self.user.email, str(i), str(i))
        self.assertEqual(len(mail.outbox), 5)

    def test_quota_ip(self):
        for i in range(20):
            service.demander(f'{i}@example.org', 'ip', str(i))
        service.demander(self.user.email, 'ip', 'session')
        self.assertFalse(mail.outbox)

    def test_autorisation(self):
        page = url('nouveau_mot_de_passe')
        self.assertRedirects(self.client.post(page, self.data), url('oubli'))
        self.valider()
        self.assertRedirects(Client().get(page), url('oubli'))
        etat = self.client.session['otp']
        self.assertIsNone(service.verifier(etat['session'], self.code()))
        self.assertIsNone(service.autorise('autre', etat['jeton']))
        with patch.object(service.timezone, 'now', return_value=timezone.now()+timedelta(minutes=10)):
            self.assertRedirects(self.client.get(page), url('oubli'))

    def test_validateurs(self):
        self.valider()
        for p, q in [('a', 'a'), (self.nouveau, self.ancien), ('123456789101112',)*2]:
            r = self.client.post(url('nouveau_mot_de_passe'), {'new_password1': p, 'new_password2': q})
            self.assertTrue(r.context['form'].errors)
        self.assertEqual(len(mail.outbox), 1)

    def test_succes(self):
        autre = Client()
        autre.force_login(self.user)
        self.valider()
        etat = self.client.session['otp']
        r = self.client.post(url('nouveau_mot_de_passe'), self.data, follow=True)
        self.assertContains(r, 'réinitialisé')
        self.assertFalse(Recuperation.objects.exists())
        self.assertIsNone(service.autorise(**etat))
        self.assertEqual(len(mail.outbox), 2)
        message = mail.outbox[1]
        self.assertEqual(message.subject, 'Smart City – Mot de passe modifié')
        self.assertIn('Bonjour Amel', message.body)
        self.assertNotIn(self.nouveau, message.body + message.alternatives[0].content)
        self.assertEqual(autre.get(url('profil')).status_code, 302)
        self.assertFalse(self.client.login(username=self.user.email, password=self.ancien))
        self.assertTrue(self.client.login(username=self.user.email, password=self.nouveau))

    def test_profil(self):
        self.client.force_login(self.user)
        self.demande()
        instant = timezone.now()
        with patch.object(service.timezone, 'now', return_value=instant):
            self.client.post(url('mot_de_passe'), dict(self.data, old_password=self.ancien))
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(instant.astimezone(ZoneInfo('Africa/Tunis')).strftime('%d/%m/%Y à %H:%M'),
                      mail.outbox[-1].body)
        self.assertFalse(Recuperation.objects.exists())
        self.assertEqual(self.client.get(url('profil')).status_code, 200)

    @patch('django.core.mail.EmailMultiAlternatives.send', side_effect=OSError('smtp'))
    def test_erreur_smtp(self, envoi):
        with self.assertLogs('utilisateurs.services.emails_securite', level='ERROR') as logs:
            self.assertContains(self.demande(), 'Si un compte actif')
        self.assertNotIn(self.user.email, str(logs.output))

    def test_double_demande(self):
        self.demande()
        self.demande()
        self.assertEqual(len(mail.outbox), 1)
        self.assertRedirects(self.verifier(self.code()), url('nouveau_mot_de_passe'))

    def test_concurrence(self):
        for _ in range(20):
            Recuperation.objects.all().delete()
            self.client = Client()
            with self.settings(OTP_MAX_COMPTE=30, OTP_RENVOI=0):
                self.concurrence()

    def concurrence(self):
        self.demande()
        session, code = self.client.session['otp']['session'], self.code()
        barriere = Barrier(2)
        def tentative():
            try:
                barriere.wait(timeout=5)
                return service.verifier(session, code)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(2) as pool:
            resultats = list(pool.map(lambda _: tentative(), range(2)))
        self.assertEqual(sum(map(bool, resultats)), 1)
