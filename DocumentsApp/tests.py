import datetime
import zipfile
from io import BytesIO

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from utilisateurs.models import Utilisateur
from .models import document


class DocumentIntegrationTests(TestCase):
    def setUp(self):
        self.agent = Utilisateur.objects.create_user(
            email='agent@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='Test',
        )

    def document_data(self, nom_doc='Autorisation de travaux'):
        return {
            'nom_doc': nom_doc,
            'date': timezone.localdate().isoformat(),
            'description': 'Document municipal de test',
            'type_doc': 'Autorisation',
            'categorie': 'Urbanisme',
            'statut': 'En_cours',
        }

    def test_anonymous_users_are_sent_to_login(self):
        response = self.client.get(reverse('Document:listdocument'))
        self.assertRedirects(
            response,
            f"{reverse('utilisateurs:connexion')}?next={reverse('Document:listdocument')}",
        )

    def test_authenticated_agents_can_create_update_view_and_delete_documents(self):
        self.client.force_login(self.agent)

        response = self.client.post(
            reverse('Document:createdocument'),
            self.document_data(),
        )
        self.assertRedirects(response, reverse('Document:listdocument'))
        item = document.objects.get(nom_doc='Autorisation de travaux')
        self.assertGreater(item.pk, 0)

        response = self.client.get(reverse('Document:listdocument'))
        self.assertContains(response, item.nom_doc)
        self.assertContains(response, reverse('Evenement:liste_evenement'))
        self.assertContains(response, reverse('utilisateurs:profil'))

        response = self.client.get(reverse('Document:detaildocument', args=[item.pk]))
        self.assertContains(response, item.description)

        response = self.client.post(
            reverse('Document:updatedocument', args=[item.pk]),
            self.document_data('Autorisation modifiée'),
        )
        self.assertRedirects(response, reverse('Document:listdocument'))
        item.refresh_from_db()
        self.assertEqual(item.nom_doc, 'Autorisation modifiée')

        response = self.client.post(reverse('Document:deletedocument', args=[item.pk]))
        self.assertRedirects(response, reverse('Document:listdocument'))
        self.assertFalse(document.objects.filter(pk=item.pk).exists())

    def test_document_search_filters_by_name(self):
        self.client.force_login(self.agent)
        document.objects.create(**self.document_data('Contrat de voirie'))
        document.objects.create(**self.document_data('Facture municipale'))

        response = self.client.get(reverse('Document:listdocument'), {'q': 'voirie'})

        self.assertContains(response, 'Contrat de voirie')
        self.assertNotContains(response, 'Facture municipale')

    def test_document_search_matches_accented_category_display_names(self):
        self.client.force_login(self.agent)
        document.objects.create(
            **{
                **self.document_data('Acte municipal'),
                'categorie': 'Etat civil',
            }
        )

        response = self.client.get(reverse('Document:listdocument'), {'q': 'État civil'})

        self.assertContains(response, 'Acte municipal')

    def test_document_status_statistics_are_shown_above_the_list(self):
        self.client.force_login(self.agent)
        document.objects.create(**self.document_data('En attente'))
        document.objects.create(**{**self.document_data('Approuvé'), 'statut': 'Valide'})
        document.objects.create(**{**self.document_data('Classé'), 'statut': 'Archive'})

        response = self.client.get(reverse('Document:listdocument'))

        self.assertEqual(
            response.context['document_stats'],
            {'total': 3, 'en_cours': 1, 'valides': 1, 'archives': 1},
        )
        self.assertContains(response, 'Total des documents')
        self.assertContains(response, 'Documents archivés')

    def test_document_filters_cover_category_status_and_date_range(self):
        self.client.force_login(self.agent)
        today = timezone.localdate()
        document.objects.create(
            **{
                **self.document_data('Contrat de voirie'),
                'date': today - datetime.timedelta(days=2),
                'type_doc': 'Contrat',
                'categorie': 'Urbanisme',
                'statut': 'Valide',
            }
        )
        document.objects.create(
            **{
                **self.document_data('Contrat financier'),
                'date': today - datetime.timedelta(days=1),
                'type_doc': 'Contrat',
                'categorie': 'Finances',
                'statut': 'Archive',
            }
        )
        document.objects.create(
            **{
                **self.document_data('Facture de voirie'),
                'type_doc': 'Facture',
                'categorie': 'Urbanisme',
                'statut': 'Valide',
            }
        )

        response = self.client.get(
            reverse('Document:listdocument'),
            {
                'q': 'urbanisme',
                'statut': 'Valide',
                'date_debut': (today - datetime.timedelta(days=3)).isoformat(),
                'date_fin': (today - datetime.timedelta(days=1)).isoformat(),
                'tri': 'date',
            },
        )

        self.assertContains(response, 'Contrat de voirie')
        self.assertNotContains(response, 'Contrat financier')
        self.assertNotContains(response, 'Facture de voirie')

    def test_document_list_is_paginated_and_keeps_filters_on_next_page(self):
        self.client.force_login(self.agent)
        for index in range(12):
            document.objects.create(**self.document_data(f'Rapport pagination {index}'))

        first_page = self.client.get(reverse('Document:listdocument'), {'q': 'pagination'})
        second_page = self.client.get(
            reverse('Document:listdocument'),
            {'q': 'pagination', 'page': '2'},
        )

        self.assertEqual(first_page.context['page_obj'].paginator.count, 12)
        self.assertEqual(len(first_page.context['document_list']), 10)
        self.assertEqual(len(second_page.context['document_list']), 2)
        self.assertContains(second_page, 'q=pagination&amp;page=1')

    def test_exports_include_all_matching_documents_and_correct_file_formats(self):
        self.client.force_login(self.agent)
        document.objects.create(**self.document_data('Contrat électricité'))
        document.objects.create(**self.document_data('Contrat de voirie'))
        document.objects.create(**self.document_data('Facture municipale'))

        csv_response = self.client.get(
            reverse('Document:exportdocument', args=['csv']),
            {'q': 'contrat', 'page': '999'},
        )
        self.assertEqual(csv_response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('Contrat électricité'.encode('utf-8'), csv_response.content)
        self.assertNotIn(b'Facture municipale', csv_response.content)

        excel_response = self.client.get(
            reverse('Document:exportdocument', args=['excel']),
            {'q': 'contrat'},
        )
        with zipfile.ZipFile(BytesIO(excel_response.content)) as workbook:
            worksheet = workbook.read('xl/worksheets/sheet1.xml').decode('utf-8')
            styles = workbook.read('xl/styles.xml').decode('utf-8')
        self.assertIn('Contrat électricité', worksheet)
        self.assertNotIn('Facture municipale', worksheet)
        self.assertIn('s="1"', worksheet)
        self.assertIn('FF166534', styles)
        self.assertIn('s="2"', worksheet)

        pdf_response = self.client.get(
            reverse('Document:exportdocument', args=['pdf']),
            {'q': 'contrat'},
        )
        self.assertEqual(pdf_response['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_response.content.startswith(b'%PDF-1.4'))
        self.assertIn('Contrat électricité'.encode('cp1252'), pdf_response.content)
        self.assertIn('Nom du document'.encode('cp1252'), pdf_response.content)
        self.assertIn(b'0.090 0.400 0.250 rg', pdf_response.content)
        self.assertNotIn(b'Facture municipale', pdf_response.content)

    def test_export_requires_authentication(self):
        response = self.client.get(reverse('Document:exportdocument', args=['csv']))

        self.assertRedirects(
            response,
            f"{reverse('utilisateurs:connexion')}?next={reverse('Document:exportdocument', args=['csv'])}",
        )

    def test_document_date_cannot_be_in_the_past(self):
        self.client.force_login(self.agent)
        data = self.document_data('Document trop ancien')
        data['date'] = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()

        response = self.client.post(reverse('Document:createdocument'), data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'La date du document doit',
        )
        self.assertFalse(document.objects.filter(nom_doc='Document trop ancien').exists())
