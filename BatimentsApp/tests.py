import csv
import datetime
import io
import xml.etree.ElementTree as ElementTree
import zipfile

from django.test import TestCase
from django.urls import reverse

from utilisateurs.models import Utilisateur
from .models import Batiment


class BatimentTests(TestCase):
    def setUp(self):
        self.user = Utilisateur.objects.create_user(
            email='agent@example.com',
            password='test-password',
            nom='Agent',
            prenom='Municipal',
        )
        self.client.force_login(self.user)
        self.batiment = Batiment.objects.create(
            nom='Hotel de ville',
            type='hv',
            adresse='1 place centrale',
            description='Accueil municipal',
            capacite=120,
            horaires='Lun-Ven 08:00-17:00',
            etat='b',
            date=datetime.date(2020, 1, 15),
        )

    def test_list_and_detail(self):
        list_response = self.client.get(reverse('Batiments:liste_batiment'))
        detail_response = self.client.get(
            reverse('Batiments:detail_batiment', args=[self.batiment.pk])
        )
        self.assertEqual(list_response.status_code, 200)
        self.assertContains(list_response, 'Hotel de ville')
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, '1 place centrale')

    def test_create_update_and_delete(self):
        create_response = self.client.post(
            reverse('Batiments:ajouter_batiment'),
            {
                'nom': 'Bibliotheque',
                'type': 'bib',
                'adresse': '5 rue des livres',
                'description': '',
                'capacite': 80,
                'horaires': '',
                'etat': 'm',
                'date': '2024-03-10',
            },
        )
        self.assertEqual(create_response.status_code, 302)
        created = Batiment.objects.get(nom='Bibliotheque')

        update_response = self.client.post(
            reverse('Batiments:modifier_batiment', args=[created.pk]),
            {
                'nom': 'Bibliotheque centrale',
                'type': 'bib',
                'adresse': '5 rue des livres',
                'description': 'Nouvelle description',
                'capacite': 100,
                'horaires': 'Mar-Sam 09:00-18:00',
                'etat': 'b',
                'date': '2024-03-10',
            },
        )
        self.assertEqual(update_response.status_code, 302)
        created.refresh_from_db()
        self.assertEqual(created.nom, 'Bibliotheque centrale')
        self.assertEqual(created.capacite, 100)

        delete_response = self.client.post(
            reverse('Batiments:supprimer_batiment', args=[created.pk])
        )
        self.assertEqual(delete_response.status_code, 302)
        self.assertFalse(Batiment.objects.filter(pk=created.pk).exists())

    def test_search_by_name_and_id(self):
        response = self.client.get(
            reverse('Batiments:liste_batiment'),
            {'q': 'Hotel'},
        )
        self.assertContains(response, 'Hotel de ville')

        address_response = self.client.get(
            reverse('Batiments:liste_batiment'),
            {'q': 'centrale'},
        )
        self.assertContains(address_response, 'Hotel de ville')

    def test_filters_sort_and_page_size(self):
        Batiment.objects.create(
            nom='Centre sportif',
            type='cs',
            adresse='12 avenue du sport',
            capacite=300,
            etat='m',
            date=datetime.date(2022, 6, 1),
        )
        Batiment.objects.create(
            nom='Annexe sportive',
            type='cs',
            adresse='14 avenue du sport',
            capacite=80,
            etat='b',
            date=datetime.date(2023, 6, 1),
        )

        response = self.client.get(
            reverse('Batiments:liste_batiment'),
            {'q': 'sport', 'type': 'cs', 'etat': 'm', 'tri': '-capacite', 'page_size': '25'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].paginator.count, 1)
        self.assertEqual(response.context['page_obj'].object_list[0].nom, 'Centre sportif')
        self.assertEqual(response.context['page_obj'].paginator.per_page, 25)

    def test_exports_use_filters_and_return_requested_formats(self):
        Batiment.objects.create(
            nom='Centre sportif',
            type='cs',
            adresse='12 avenue du sport',
            capacite=300,
            etat='m',
            date=datetime.date(2022, 6, 1),
        )
        query = {'type': 'cs', 'etat': 'm'}
        csv_response = self.client.get(
            reverse('Batiments:export_batiments', args=['csv']), query
        )
        rows = list(csv.reader(io.StringIO(csv_response.content.decode('utf-8-sig'))))
        self.assertEqual(csv_response.status_code, 200)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], 'Centre sportif')

        excel_response = self.client.get(
            reverse('Batiments:export_batiments', args=['excel']), query
        )
        self.assertEqual(excel_response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(excel_response.content)) as workbook:
            self.assertIn('xl/worksheets/sheet1.xml', workbook.namelist())
            for path in workbook.namelist():
                if path.endswith(('.xml', '.rels')):
                    ElementTree.fromstring(workbook.read(path))
            sheet = workbook.read('xl/worksheets/sheet1.xml').decode('utf-8')
            self.assertIn('Centre sportif', sheet)
            self.assertNotIn('Hotel de ville', sheet)

        pdf_response = self.client.get(
            reverse('Batiments:export_batiments', args=['pdf']), query
        )
        self.assertEqual(pdf_response.status_code, 200)
        self.assertTrue(pdf_response.content.startswith(b'%PDF-1.4'))
        xref_offset = int(pdf_response.content.rsplit(b'startxref\n', 1)[1].splitlines()[0])
        self.assertEqual(pdf_response.content[xref_offset:xref_offset + 4], b'xref')

    def test_invalid_export_format_returns_not_found(self):
        response = self.client.get(
            reverse('Batiments:export_batiments', args=['unknown'])
        )
        self.assertEqual(response.status_code, 404)
