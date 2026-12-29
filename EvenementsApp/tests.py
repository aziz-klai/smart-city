import csv
from datetime import datetime, timedelta
from io import BytesIO, StringIO

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from utilisateurs.models import Utilisateur
from .models import Evenement
from .forms import EvenementForm


class EvenementIntegrationTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser(
            email='admin@example.com',
            password='SecureTestPass123!',
            nom='Admin',
            prenom='Test',
        )
        self.agent = Utilisateur.objects.create_user(
            email='agent@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='Test',
        )
        self.evenement = Evenement.objects.create(
            nom='Festival municipal',
            description='Événement de test',
            type='f',
            date_heure='2026-12-01T18:30:00Z',
            lieu='Centre-ville',
            capacite=100,
            statut='p',
        )

    def test_anonymous_users_are_sent_to_login(self):
        response = self.client.get(reverse('Evenement:liste_evenement'))
        self.assertRedirects(
            response,
            f"{reverse('utilisateurs:connexion')}?next={reverse('Evenement:liste_evenement')}",
        )

    def test_authenticated_agents_can_view_events(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse('Evenement:liste_evenement'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.evenement.nom)
        self.assertContains(response, reverse('Evenement:export_evenement'))
        self.assertContains(response, reverse('Evenement:liste_evenement'))
        self.assertContains(response, reverse('Evenement:create_evenement'))
        self.assertContains(response, reverse('Evenement:update_evenement', args=[self.evenement.pk]))
        self.assertContains(response, reverse('Evenement:delete_evenement', args=[self.evenement.pk]))
        self.assertContains(response, reverse('utilisateurs:profil'))
        self.assertNotContains(response, reverse('utilisateurs:liste'))
        self.assertContains(response, reverse('batiments'))
        self.assertContains(response, reverse('documents'))
        self.assertContains(response, reverse('Transport:liste_transports'))

    def test_administrator_navigation_links_both_modules(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('Evenement:liste_evenement'))
        self.assertContains(response, reverse('Evenement:liste_evenement'))
        self.assertContains(response, reverse('utilisateurs:liste'))

    def test_agents_can_create_update_and_delete_events(self):
        self.client.force_login(self.agent)
        future_date = (timezone.localdate() + timedelta(days=1)).isoformat() + 'T16:00'
        response = self.client.post(reverse('Evenement:create_evenement'), {
            'nom': 'Événement agent',
            'description': 'Créé par un agent municipal',
            'type': 'r',
            'date_heure': future_date,
            'lieu': 'Mairie',
            'capacite': 40,
            'statut': 'p',
        })
        self.assertRedirects(response, reverse('Evenement:liste_evenement'))
        evenement = Evenement.objects.get(nom='Événement agent')

        response = self.client.post(
            reverse('Evenement:update_evenement', args=[evenement.pk]),
            {
                'nom': 'Événement modifié',
                'description': 'Modifié par un agent municipal',
                'type': 'r',
                'date_heure': future_date,
                'lieu': 'Mairie',
                'capacite': 45,
                'statut': 'p',
            },
        )
        self.assertRedirects(response, reverse('Evenement:liste_evenement'))
        evenement.refresh_from_db()
        self.assertEqual(evenement.nom, 'Événement modifié')

        response = self.client.post(reverse('Evenement:delete_evenement', args=[evenement.pk]))
        self.assertRedirects(response, reverse('Evenement:liste_evenement'))
        self.assertFalse(Evenement.objects.filter(pk=evenement.pk).exists())

    def test_administrator_can_create_event_with_generated_id(self):
        self.client.force_login(self.admin)
        future_date = (timezone.localdate() + timedelta(days=1)).isoformat() + 'T16:00'
        response = self.client.post(reverse('Evenement:create_evenement'), {
            'nom': 'Réunion publique',
            'description': 'Réunion de quartier',
            'type': 'r',
            'date_heure': future_date,
            'lieu': 'Mairie',
            'capacite': 40,
            'statut': 'p',
        })
        self.assertRedirects(response, reverse('Evenement:liste_evenement'))
        evenement = Evenement.objects.get(nom='Réunion publique')
        self.assertIsNotNone(evenement.pk)

    def test_event_form_rejects_past_date(self):
        past_date = timezone.localdate() - timedelta(days=1)
        form = EvenementForm(data={
            'nom': 'Événement passé',
            'description': 'Date invalide',
            'type': 'r',
            'date_heure': past_date.isoformat() + 'T16:00',
            'lieu': 'Mairie',
            'capacite': 40,
            'statut': 'p',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('date_heure', form.errors)

    def test_event_form_accepts_today_or_future_date(self):
        valid_date = timezone.localdate()
        form = EvenementForm(data={
            'nom': 'Événement actuel',
            'description': 'Date valide',
            'type': 'r',
            'date_heure': valid_date.isoformat() + 'T16:00',
            'lieu': 'Mairie',
            'capacite': 40,
            'statut': 'p',
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_event_list_filters_by_type_status_and_date_range(self):
        self.client.force_login(self.agent)
        Evenement.objects.create(
            nom='Atelier municipal',
            description='Autre date',
            type='f',
            date_heure='2026-12-02T18:30:00Z',
            lieu='Centre-ville',
            capacite=20,
            statut='p',
        )
        Evenement.objects.create(
            nom='Festival terminé',
            description='Autre statut',
            type='f',
            date_heure='2026-12-01T18:30:00Z',
            lieu='Centre-ville',
            capacite=30,
            statut='t',
        )
        Evenement.objects.create(
            nom='Réunion prévue',
            description='Autre type',
            type='r',
            date_heure='2026-12-01T18:30:00Z',
            lieu='Mairie',
            capacite=40,
            statut='p',
        )

        response = self.client.get(reverse('Evenement:liste_evenement'), {
            'type': 'f',
            'statut': 'p',
            'date_debut': '2026-12-01',
            'date_fin': '2026-12-01',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['object_list'].values_list('nom', flat=True)),
            ['Festival municipal'],
        )
        self.assertEqual(response.context['total_evenements'], 4)
        self.assertEqual(response.context['evenements_prevus'], 3)
        self.assertEqual(response.context['capacite_totale'], 190)

    def test_event_list_sorts_by_date_and_preserves_filters_in_pagination(self):
        self.client.force_login(self.agent)
        for index in range(10):
            Evenement.objects.create(
                nom=f'Événement {index}',
                description='Événement de test',
                type='f',
                date_heure=f'2026-12-{index + 2:02d}T18:30:00Z',
                lieu='Centre-ville',
                capacite=10,
                statut='p',
            )

        response = self.client.get(reverse('Evenement:liste_evenement'), {
            'type': 'f',
            'tri': 'date_desc',
        })
        self.assertEqual(response.context['object_list'].first().nom, 'Événement 9')
        self.assertEqual(response.context['page_obj'].paginator.count, 11)

        response = self.client.get(reverse('Evenement:liste_evenement'), {
            'type': 'f',
            'page': '2',
        })
        self.assertEqual(response.context['page_obj'].number, 2)
        self.assertContains(response, '?page=1&amp;type=f')

    def test_event_list_reports_invalid_date_ranges(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse('Evenement:liste_evenement'), {
            'date_debut': '2026-12-02',
            'date_fin': '2026-12-01',
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['filter_form'].has_error('date_fin'))
        self.assertEqual(response.context['page_obj'].paginator.count, 1)

    def test_anonymous_users_cannot_export_events(self):
        response = self.client.get(reverse('Evenement:export_evenement'), {'format': 'csv'})
        self.assertRedirects(
            response,
            f"{reverse('utilisateurs:connexion')}?next={reverse('Evenement:export_evenement')}%3Fformat%3Dcsv",
        )

    def test_event_list_exports_filtered_events_as_csv_excel_and_pdf(self):
        self.client.force_login(self.agent)
        Evenement.objects.create(
            nom='Réunion non filtrée',
            description='Ne doit pas être exportée',
            type='r',
            date_heure='2026-12-03T18:30:00Z',
            lieu='Mairie',
            capacite=20,
            statut='p',
        )
        export_url = reverse('Evenement:export_evenement')

        csv_response = self.client.get(export_url, {'format': 'csv', 'type': 'f'})
        self.assertEqual(csv_response.status_code, 200)
        self.assertEqual(csv_response['Content-Type'], 'text/csv; charset=utf-8')
        csv_rows = list(csv.reader(StringIO(csv_response.content.decode('utf-8-sig'))))
        self.assertEqual(len(csv_rows), 2)
        self.assertEqual(csv_rows[1][1], self.evenement.nom)

        excel_response = self.client.get(export_url, {'format': 'xlsx', 'type': 'f'})
        self.assertEqual(excel_response.status_code, 200)
        workbook = load_workbook(BytesIO(excel_response.content), read_only=True)
        excel_row = list(workbook.active.values)[1]
        self.assertEqual(excel_row[1], self.evenement.nom)
        self.assertEqual(excel_row[4], datetime(2026, 12, 1, 18, 30))
        workbook.close()

        pdf_response = self.client.get(export_url, {'format': 'pdf', 'type': 'f'})
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_response.content.startswith(b'%PDF-'))

    def test_event_export_rejects_invalid_format_and_filters(self):
        self.client.force_login(self.agent)
        export_url = reverse('Evenement:export_evenement')
        self.assertEqual(
            self.client.get(export_url, {'format': 'xml'}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(export_url, {
                'format': 'csv',
                'date_debut': '2026-12-02',
                'date_fin': '2026-12-01',
            }).status_code,
            400,
        )
