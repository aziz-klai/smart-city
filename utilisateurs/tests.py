import csv
from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from .models import AlerteConnexion, JournalConnexion, Utilisateur
from .services.ia import ModeleIAIndisponible
from .services.ia.anomaly import analyser_evenement
from .services.ia.forecast import construire_series_horaires


class UtilisateursCRUDTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser(
            email='admin@example.com', password='SecureTestPass123!', nom='Admin', prenom='Test'
        )
        self.agent = Utilisateur.objects.create_user(
            email='agent@example.com', password='SecureTestPass123!', nom='Agent', prenom='Test'
        )

    def test_utilisateurs_root_displays_email_login(self):
        response = self.client.get(reverse('utilisateurs:connexion'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')

    def test_authenticated_visits_to_login_url_still_show_login_form(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('utilisateurs:connexion'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Connexion')

    def test_login_redirects_to_events(self):
        response = self.client.post(reverse('utilisateurs:connexion'), {
            'username': self.admin.email,
            'password': 'SecureTestPass123!',
        })
        self.assertRedirects(response, reverse('dashboard'))

    def test_logout_returns_to_login(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('utilisateurs:deconnexion'))
        self.assertRedirects(response, reverse('utilisateurs:connexion'))
        self.assertRedirects(
            self.client.get(reverse('Evenement:liste_evenement')),
            f"{reverse('utilisateurs:connexion')}?next={reverse('Evenement:liste_evenement')}",
        )

    def test_root_redirects_to_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('utilisateurs:connexion'), response['Location'])

    def test_dashboard_describes_project_and_links_all_four_modules(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'application web interne')
        for module_url in (
            reverse('Evenement:liste_evenement'),
            reverse('batiments'),
            reverse('documents'),
            reverse('Transport:liste_transports'),
        ):
            self.assertContains(response, module_url)

    def test_other_modules_require_login(self):
        for module_name in ('batiments', 'documents'):
            response = self.client.get(reverse(module_name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('utilisateurs:connexion'), response['Location'])
        self.client.force_login(self.agent)
        response = self.client.get(reverse('batiments'))
        self.assertContains(response, 'Gestion des bâtiments')
        response = self.client.get(reverse('Transport:liste_transports'))
        self.assertEqual(response.status_code, 200)

    def test_registration_creates_a_non_admin_account(self):
        registration_page = self.client.get(reverse('utilisateurs:inscription'))
        self.assertContains(registration_page, 'Créer un compte')
        response = self.client.post(reverse('utilisateurs:inscription'), {
            'nom': 'Nouveau',
            'prenom': 'Agent',
            'email': 'new-agent@example.com',
            'telephone': '+216 12345678',
            'password1': 'ComplexPass123!',
            'password2': 'ComplexPass123!',
        })
        self.assertRedirects(response, reverse('utilisateurs:connexion'))
        user = Utilisateur.objects.get(email='new-agent@example.com')
        self.assertTrue(user.check_password('ComplexPass123!'))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_agent_can_update_own_profile(self):
        self.client.force_login(self.agent)
        response = self.client.post(reverse('utilisateurs:profil'), {
            'nom': 'Agent modifié',
            'prenom': 'Test',
            'email': 'agent-updated@example.com',
            'telephone': '+216 98765432',
            'date_naissance': '',
        })
        self.assertRedirects(response, reverse('utilisateurs:profil'))
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.email, 'agent-updated@example.com')
        self.assertEqual(self.agent.telephone, '+216 98765432')
        self.assertFalse(self.agent.is_staff)

    def test_registration_rejects_duplicate_email(self):
        response = self.client.post(reverse('utilisateurs:inscription'), {
            'nom': 'Agent',
            'prenom': 'Deux',
            'email': self.agent.email.upper(),
            'password1': 'ComplexPass123!',
            'password2': 'ComplexPass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Utilisateur.objects.count(), 2)

    def test_crud_admin(self):
        self.client.force_login(self.admin)
        data = {'nom': 'Dupont', 'prenom': 'Leila', 'email': 'leila@example.com',
                'telephone': '+216 12345678', 'role': 'agent', 'statut': 'actif',
                'password1': 'SecureTestPass123!', 'password2': 'SecureTestPass123!'}
        rep = self.client.post(reverse('utilisateurs:ajouter'), data)
        self.assertRedirects(rep, reverse('utilisateurs:liste'))
        created = Utilisateur.objects.get(email='leila@example.com')
        self.assertTrue(created.check_password('SecureTestPass123!'))
        self.assertContains(self.client.get(reverse('utilisateurs:liste')), 'leila@example.com')
        self.assertEqual(self.client.get(reverse('utilisateurs:detail', args=[created.pk])).status_code, 200)
        data = {'nom':'Dupont', 'prenom':'Leila', 'email':'new@example.com',
                'role':'agent', 'statut':'actif'}
        rep = self.client.post(reverse('utilisateurs:modifier', args=[created.pk]), data)
        self.assertRedirects(rep, reverse('utilisateurs:liste'))
        created.refresh_from_db()
        self.assertEqual(created.email, 'new@example.com')
        rep = self.client.post(reverse('utilisateurs:supprimer', args=[created.pk]))
        self.assertRedirects(rep, reverse('utilisateurs:liste'))
        self.assertFalse(Utilisateur.objects.filter(pk=created.pk).exists())

    def test_invalid_duplicate_email_and_password(self):
        self.client.force_login(self.admin)
        rep = self.client.post(reverse('utilisateurs:ajouter'), {
            'nom': 'Test', 'prenom': 'D', 'email': 'AGENT@example.com',
            'role':'agent', 'statut':'actif', 'password1':'test12345', 'password2':'different'
        })
        self.assertEqual(rep.status_code, 400)
        self.assertEqual(Utilisateur.objects.count(), 2)

    def test_agent_cannot_access_administration(self):
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse('utilisateurs:liste')).status_code, 403)
        self.assertEqual(self.client.post(reverse('utilisateurs:supprimer', args=[self.admin.pk])).status_code, 403)

    def test_delete_requires_post(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('utilisateurs:supprimer', args=[self.agent.pk])).status_code, 200)
        self.assertTrue(Utilisateur.objects.filter(pk=self.agent.pk).exists())

    def test_cannot_delete_self(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('utilisateurs:supprimer', args=[self.admin.pk]))
        self.assertTrue(Utilisateur.objects.filter(pk=self.admin.pk).exists())

    def test_deactivate(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('utilisateurs:desactiver', args=[self.agent.pk])).status_code, 405)
        self.client.post(reverse('utilisateurs:desactiver', args=[self.agent.pk]))
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.is_active)


class UtilisateursSprint2Tests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser(
            email='admin@example.com',
            password='SecureTestPass123!',
            nom='Admin',
            prenom='Aline',
        )
        self.client.force_login(self.admin)

    def creer_utilisateur(self, **kwargs):
        data = {
            'nom': 'Dupont',
            'prenom': 'Leila',
            'email': 'leila.dupont@example.com',
            'telephone': '+216 12345678',
            'date_naissance': self.date_pour_age(30),
            'is_active': True,
            'is_staff': False,
        }
        data.update(kwargs)
        return Utilisateur.objects.create_user(
            password='SecureTestPass123!',
            **data,
        )

    @staticmethod
    def date_pour_age(age):
        today = timezone.localdate()
        try:
            return today.replace(year=today.year - age)
        except ValueError:
            return today.replace(year=today.year - age, month=2, day=28)

    def test_global_search_matches_each_identity_field_and_combines_filters(self):
        attendu = self.creer_utilisateur(is_active=False)
        self.creer_utilisateur(
            nom='Autre',
            prenom='Mina',
            email='autre@example.com',
            is_active=False,
        )
        response = self.client.get(
            reverse('utilisateurs:liste'),
            {
                'q': 'DUP',
                'statut': 'inactif',
                'age': '26-35',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, attendu.email)
        self.assertEqual(response.context['page_obj'].paginator.count, 1)
        self.assertContains(
            response,
            f'{reverse("utilisateurs:export_pdf")}?q=DUP&amp;statut=inactif&amp;age=26-35',
        )
        for recherche in ('LEI', 'LEILA.DUPONT@'):
            response = self.client.get(
                reverse('utilisateurs:liste'),
                {'q': recherche, 'statut': 'inactif', 'age': '26-35'},
            )
            self.assertEqual(response.context['page_obj'].paginator.count, 1)

    def test_combined_search_has_case_insensitive_no_result_message(self):
        response = self.client.get(
            reverse('utilisateurs:liste'),
            {'q': 'DOES-NOT-EXIST'},
        )

        self.assertContains(response, 'Aucun utilisateur ne correspond')
        self.assertEqual(response.context['page_obj'].paginator.count, 0)

    def test_sorting_and_pagination_preserve_filters(self):
        for index in range(12):
            self.creer_utilisateur(
                nom=f'Personne {index:02}',
                prenom='Test',
                email=f'personne{index}@example.com',
            )

        response = self.client.get(
            reverse('utilisateurs:liste'),
            {'q': 'Personne', 'tri': '-nom', 'page': '2'},
        )

        self.assertEqual(response.context['page_obj'].number, 2)
        self.assertEqual(response.context['page_obj'].paginator.count, 12)
        self.assertEqual(response.context['page_obj'].paginator.per_page, 10)
        self.assertEqual(len(response.context['page_obj']), 2)
        self.assertIn('q=Personne', response.context['pagination_query'])
        self.assertIn('tri=-nom', response.context['pagination_query'])
        self.assertEqual(
            response.context['page_obj'].object_list[0].nom,
            'Personne 01',
        )

    def test_age_groups_are_disjoint_at_boundaries(self):
        for age in (18, 25, 26, 35, 36, 49, 50):
            self.creer_utilisateur(
                nom=f'Age {age}',
                prenom='Test',
                email=f'age{age}@example.com',
                date_naissance=self.date_pour_age(age),
            )

        response_36_49 = self.client.get(
            reverse('utilisateurs:liste'),
            {'age': '36-49'},
        )
        response_18_25 = self.client.get(
            reverse('utilisateurs:liste'),
            {'age': '18-25'},
        )
        response_26_35 = self.client.get(
            reverse('utilisateurs:liste'),
            {'age': '26-35'},
        )
        response_50_plus = self.client.get(
            reverse('utilisateurs:liste'),
            {'age': '50+'},
        )

        self.assertEqual(response_18_25.context['page_obj'].paginator.count, 2)
        self.assertEqual(response_26_35.context['page_obj'].paginator.count, 2)
        self.assertEqual(response_36_49.context['page_obj'].paginator.count, 2)
        self.assertEqual(response_50_plus.context['page_obj'].paginator.count, 1)

    def test_birth_date_validation_applies_to_creation_edit_and_profile(self):
        underage = self.date_pour_age(17).isoformat()
        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        creation_data = {
            'nom': 'Jeune',
            'prenom': 'Utilisateur',
            'email': 'jeune@example.com',
            'telephone': '',
            'role': 'agent',
            'statut': 'actif',
            'password1': 'SecureTestPass123!',
            'password2': 'SecureTestPass123!',
        }
        for date_naissance in (underage, future):
            response = self.client.post(
                reverse('utilisateurs:ajouter'),
                {**creation_data, 'date_naissance': date_naissance},
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn('date_naissance', response.context['form'].errors)
        self.assertFalse(Utilisateur.objects.filter(email='jeune@example.com').exists())
        response = self.client.post(
            reverse('utilisateurs:ajouter'),
            {
                **creation_data,
                'email': 'majeur@example.com',
                'date_naissance': self.date_pour_age(18).isoformat(),
            },
        )
        self.assertRedirects(response, reverse('utilisateurs:liste'))
        self.assertTrue(Utilisateur.objects.filter(email='majeur@example.com').exists())

        agent = self.creer_utilisateur()
        date_initiale = agent.date_naissance
        self.client.force_login(self.admin)
        modification_data = {
            'nom': agent.nom,
            'prenom': agent.prenom,
            'email': agent.email,
            'telephone': agent.telephone,
            'role': 'agent',
            'statut': 'actif',
        }
        response = self.client.post(
            reverse('utilisateurs:modifier', args=[agent.pk]),
            {**modification_data, 'date_naissance': underage},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('date_naissance', response.context['form'].errors)
        agent.refresh_from_db()
        self.assertEqual(agent.date_naissance, date_initiale)

        self.client.force_login(agent)
        profil_data = {
            'nom': agent.nom,
            'prenom': agent.prenom,
            'email': agent.email,
            'telephone': agent.telephone,
        }
        for date_naissance in (underage, future):
            response = self.client.post(
                reverse('utilisateurs:profil'),
                {**profil_data, 'date_naissance': date_naissance},
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn('date_naissance', response.context['form'].errors)
        agent.refresh_from_db()
        self.assertEqual(agent.date_naissance, date_initiale)

    def test_legacy_invalid_and_missing_birth_dates_are_reported_separately(self):
        self.creer_utilisateur(email='adulte@example.com')
        mineur = self.creer_utilisateur(
            email='mineur@example.com',
            date_naissance=self.date_pour_age(17),
        )
        future = self.creer_utilisateur(
            email='future@example.com',
            date_naissance=timezone.localdate() + timedelta(days=1),
        )
        self.creer_utilisateur(email='sans-date@example.com', date_naissance=None)

        response = self.client.get(reverse('utilisateurs:liste'))
        repartition = {
            groupe['label']: groupe['count']
            for groupe in response.context['stats']['repartition']
        }

        self.assertEqual(repartition['18-25'], 0)
        self.assertEqual(repartition['26-35'], 1)
        self.assertEqual(repartition['36-49'], 0)
        self.assertEqual(repartition['50+'], 0)
        self.assertEqual(repartition['Non renseigné'], 2)
        self.assertEqual(repartition['Données non conformes'], 2)
        mineur.refresh_from_db()
        future.refresh_from_db()
        self.assertEqual(mineur.date_naissance, self.date_pour_age(17))
        self.assertEqual(future.date_naissance, timezone.localdate() + timedelta(days=1))

    def test_statistics_include_roles_statuses_and_age_bands(self):
        self.creer_utilisateur(is_active=False, is_staff=True)

        response = self.client.get(reverse('utilisateurs:liste'))
        stats = response.context['stats']

        self.assertEqual(stats['total'], 2)
        self.assertEqual(stats['actifs'], 1)
        self.assertEqual(stats['inactifs'], 1)
        self.assertEqual(stats['administrateurs'], 2)
        self.assertEqual(stats['agents'], 0)
        self.assertEqual(sum(row['count'] for row in stats['repartition']), 2)
        self.assertEqual(sum(row['count'] for row in stats['repartition_statut']), 2)
        self.assertEqual(sum(row['count'] for row in stats['repartition_role']), 2)
        self.assertEqual(stats['repartition'][0]['donut_pct'], 0)
        self.assertContains(response, 'class="user-age-donut"')
        self.assertContains(response, 'class="user-export-menu"')
        self.assertContains(response, 'Répartition par statut')
        self.assertContains(response, 'Répartition par rôle')

    def test_exports_apply_filters_and_include_all_pages_without_credentials(self):
        for index in range(12):
            self.creer_utilisateur(
                nom=f'Export {index:02}',
                prenom='Test',
                email=f'export{index}@example.com',
            )
        self.creer_utilisateur(
            nom='Excluded',
            prenom='Test',
            email='excluded@example.com',
            is_active=False,
        )
        params = {'q': 'Export', 'statut': 'actif', 'page': '2'}

        csv_response = self.client.get(reverse('utilisateurs:export_csv'), params)
        csv_rows = list(csv.reader(StringIO(csv_response.content.decode('utf-8-sig'))))
        self.assertEqual(csv_response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(len(csv_rows), 13)
        self.assertNotIn('password', ''.join(csv_rows[0]).lower())
        self.assertNotIn('pbkdf2', csv_response.content.decode('utf-8-sig'))
        self.assertNotIn('SecureTestPass123!', csv_response.content.decode('utf-8-sig'))
        self.assertNotIn('excluded@example.com', csv_response.content.decode('utf-8-sig'))

        excel_response = self.client.get(reverse('utilisateurs:export_excel'), params)
        workbook = load_workbook(BytesIO(excel_response.content), read_only=True)
        sheet = workbook['Utilisateurs']
        self.assertEqual(sheet.max_row, 13)
        self.assertEqual(sheet['A2'].value, 'Export 00')
        self.assertEqual(
            excel_response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.assertNotIn('password', [cell.value.lower() for cell in sheet[1]])

        pdf_response = self.client.get(reverse('utilisateurs:export_pdf'), params)
        self.assertEqual(pdf_response['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_response.content.startswith(b'%PDF-'))

    def test_management_statistics_and_exports_are_admin_only(self):
        agent = self.creer_utilisateur()
        urls = (
            reverse('utilisateurs:liste'),
            reverse('utilisateurs:ajouter'),
            reverse('utilisateurs:detail', args=[self.admin.pk]),
            reverse('utilisateurs:modifier', args=[self.admin.pk]),
            reverse('utilisateurs:supprimer', args=[self.admin.pk]),
            reverse('utilisateurs:desactiver', args=[self.admin.pk]),
            reverse('utilisateurs:export_csv'),
            reverse('utilisateurs:export_excel'),
            reverse('utilisateurs:export_pdf'),
        )

        self.client.force_login(agent)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403)

        self.client.logout()
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('utilisateurs:connexion'), response['Location'])

    def test_last_active_administrator_cannot_be_removed_or_demoted(self):
        self.client.force_login(self.admin)
        self.assertRedirects(
            self.client.post(
                reverse('utilisateurs:supprimer', args=[self.admin.pk]),
            ),
            reverse('utilisateurs:liste'),
        )
        self.assertRedirects(
            self.client.post(
                reverse('utilisateurs:desactiver', args=[self.admin.pk]),
            ),
            reverse('utilisateurs:liste'),
        )
        self.assertRedirects(
            self.client.post(
                reverse('utilisateurs:desactiver_mon_compte'),
            ),
            reverse('utilisateurs:profil'),
        )
        modification = self.client.post(
            reverse('utilisateurs:modifier', args=[self.admin.pk]),
            {
                'nom': self.admin.nom,
                'prenom': self.admin.prenom,
                'email': self.admin.email,
                'telephone': '',
                'date_naissance': '',
                'role': 'agent',
                'statut': 'actif',
            },
        )

        self.assertEqual(modification.status_code, 200)
        self.assertTrue(modification.context['form'].non_field_errors())
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_staff)


class UtilisateursIAConnexionTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser(
            email='ia-admin@example.com',
            password='SecureTestPass123!',
            nom='Admin',
            prenom='IA',
        )
        self.agent = Utilisateur.objects.create_user(
            email='ia-agent@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='IA',
        )

    def test_login_signals_log_success_and_failed_email_without_password(self):
        with patch('utilisateurs.signals._analyser_tentative'):
            response = self.client.post(reverse('utilisateurs:connexion'), {
                'username': self.agent.email,
                'password': 'SecureTestPass123!',
            })
        self.assertEqual(response.status_code, 302)
        succes = JournalConnexion.objects.get()
        self.assertTrue(succes.succes)
        self.assertEqual(succes.utilisateur, self.agent)
        self.assertEqual(len(succes.adresse_ip_pseudonymisee), 64)
        self.assertNotEqual(succes.adresse_ip_pseudonymisee, '127.0.0.1')

        self.client.logout()
        with patch('utilisateurs.signals._analyser_tentative'):
            self.client.post(reverse('utilisateurs:connexion'), {
                'username': self.agent.email,
                'password': 'IncorrectSecret123!',
            })
        echec = JournalConnexion.objects.get(succes=False)
        self.assertEqual(echec.utilisateur, self.agent)
        self.assertEqual(echec.echecs_recents, 0)
        self.assertNotIn('IncorrectSecret123!', repr(echec.__dict__))

    def test_unrecognized_login_does_not_store_the_supplied_identifier(self):
        with patch('utilisateurs.signals._analyser_tentative'):
            self.client.post(reverse('utilisateurs:connexion'), {
                'username': 'private-unknown@example.com',
                'password': 'NeverStoreThis123!',
            })
        journal = JournalConnexion.objects.get()
        self.assertIsNone(journal.utilisateur)
        self.assertNotIn('private-unknown@example.com', repr(journal.__dict__))
        self.assertNotIn('NeverStoreThis123!', repr(journal.__dict__))

    def test_login_succeeds_when_no_ai_model_is_available(self):
        with self.assertLogs('utilisateurs.signals', level='ERROR'):
            with patch(
                'utilisateurs.signals.charger_modele',
                side_effect=ModeleIAIndisponible('model absent'),
            ):
                response = self.client.post(reverse('utilisateurs:connexion'), {
                    'username': self.agent.email,
                    'password': 'SecureTestPass123!',
                })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(
            JournalConnexion.objects.filter(
                utilisateur=self.agent,
                succes=True,
            ).exists()
        )

    def test_ia_dashboard_and_alert_actions_are_staff_only(self):
        dashboard_url = reverse('utilisateurs:ia_dashboard')
        self.assertEqual(self.client.get(dashboard_url).status_code, 302)
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(dashboard_url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(dashboard_url).status_code, 200)

        connexion = JournalConnexion.objects.create(
            utilisateur=self.agent,
            succes=False,
            indices_anomalie=['Horaire inhabituel'],
            anomalie_detectee=True,
        )
        alerte = AlerteConnexion.objects.create(
            connexion=connexion,
            utilisateur=self.agent,
            indices=['Horaire inhabituel'],
        )
        self.client.force_login(self.agent)
        self.assertEqual(
            self.client.get(reverse('utilisateurs:detail_alerte', args=[alerte.pk])).status_code,
            403,
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('utilisateurs:detail_alerte', args=[alerte.pk])).status_code,
            200,
        )
        alerte.refresh_from_db()
        self.assertTrue(alerte.lue)
        self.assertEqual(
            self.client.get(reverse('utilisateurs:traiter_alerte', args=[alerte.pk])).status_code,
            405,
        )
        self.client.post(
            reverse('utilisateurs:traiter_alerte', args=[alerte.pk]),
            {'statut': AlerteConnexion.Statut.FAUSSE_ALERTE},
        )
        alerte.refresh_from_db()
        self.assertEqual(alerte.statut, AlerteConnexion.Statut.FAUSSE_ALERTE)
        self.assertEqual(alerte.traitee_par, self.admin)

    def test_dashboard_keeps_demo_and_real_activity_separate(self):
        maintenant = timezone.now()
        JournalConnexion.objects.create(
            utilisateur=self.agent,
            date_heure=maintenant,
            succes=True,
        )
        evenements_demo = [
            {
                'profil_id': 'agent_demo_001',
                'date_heure': maintenant,
                'succes': False,
                'ip_pseudonym': 'demo-ip',
                'navigateur': 'Chrome',
                'echecs_recents': 1,
                'anomalie_simulee': False,
            },
        ]
        self.client.force_login(self.admin)
        with (
            patch('utilisateurs.views.charger_evenements_demo', return_value=evenements_demo),
            patch(
                'utilisateurs.views.charger_modele',
                side_effect=ModeleIAIndisponible('model absent'),
            ),
        ):
            demo = self.client.get(reverse('utilisateurs:ia_dashboard'), {'source': 'demo'})
            reel = self.client.get(reverse('utilisateurs:ia_dashboard'), {'source': 'reel'})
        self.assertEqual(demo.context['connexions_reussies'], 0)
        self.assertEqual(demo.context['tentatives_echouees'], 1)
        self.assertEqual(reel.context['connexions_reussies'], 2)
        self.assertEqual(reel.context['tentatives_echouees'], 0)

    def test_demo_simulation_is_admin_only_and_passes_profile_to_service(self):
        url = reverse('utilisateurs:simuler_ia')
        self.client.force_login(self.agent)
        self.assertEqual(
            self.client.post(url, {'profil_id': 'agent_demo_001'}).status_code,
            403,
        )
        self.client.force_login(self.admin)
        resultat = {
            'profil_id': 'agent_demo_001',
            'date_heure': timezone.now(),
            'anomalie': True,
            'prediction_modele': True,
            'score': -0.5,
            'indices': ['Horaire inhabituel'],
            'niveau_risque': 'eleve',
            'historique_suffisant': True,
        }
        with patch('utilisateurs.views.executer_simulation', return_value=resultat) as simuler:
            response = self.client.post(url, {'profil_id': 'agent_demo_001'})
        self.assertRedirects(
            response,
            f"{reverse('utilisateurs:ia_dashboard')}?source=demo",
        )
        simuler.assert_called_once_with('agent_demo_001')

    def test_hourly_series_includes_empty_hours(self):
        debut = timezone.now().replace(minute=0, second=0, microsecond=0)
        dates, valeurs = construire_series_horaires([
            {'date_heure': debut, 'succes': True},
            {'date_heure': debut + timedelta(hours=2), 'succes': False},
        ])
        self.assertEqual(len(dates), 3)
        self.assertEqual(valeurs, [1, 0, 0])

    def test_one_failed_attempt_alone_is_not_an_anomaly(self):
        class ModeleToujoursAnomalie:
            def decision_function(self, valeurs):
                return [-1.0]

            def predict(self, valeurs):
                return [-1]

        maintenant = timezone.now()
        historique = [
            {
                'date_heure': maintenant - timedelta(days=jour),
                'succes': True,
                'navigateur': 'Chrome',
                'ip_pseudonym': 'ip-stable',
                'echecs_recents': 0,
            }
            for jour in range(1, 7)
        ]
        resultat = analyser_evenement(
            {'modele': ModeleToujoursAnomalie()},
            {
                'profil_id': str(self.agent.pk),
                'date_heure': maintenant,
                'succes': False,
                'navigateur': 'Chrome',
                'ip_pseudonym': 'ip-stable',
                'echecs_recents': 1,
            },
            historique,
        )
        self.assertTrue(resultat['prediction_modele'])
        self.assertFalse(resultat['anomalie'])
        self.assertTrue(self.admin.is_active)
