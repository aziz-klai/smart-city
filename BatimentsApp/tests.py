import csv
import datetime
import io
import itertools
import random
import xml.etree.ElementTree as ElementTree
import zipfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from utilisateurs.models import Utilisateur
from .budget import _optimiser, planifier
from .ia import analyser
from .models import Batiment, Intervention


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

    def test_dashboard_statistics(self):
        today = timezone.localdate()
        for type_, etat, capacite, annee in (
            ('cs', 'mv', 300, today.year - 60),
            ('cs', 'm', 80, today.year + 1),
        ):
            Batiment.objects.create(
                nom='Test', type=type_, adresse='Tunis', capacite=capacite,
                etat=etat, date=datetime.date(annee, 1, 1),
            )
        # Les statistiques couvrent tout le parc, même si la liste est filtrée.
        response = self.client.get(reverse('Batiments:liste_batiment'), {'type': 'hv'})
        stats = response.context['stats']
        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['capacite_totale'], 500)
        self.assertEqual(stats['a_surveiller'], 2)
        types = {d['label']: d for d in stats['repartition']}
        self.assertEqual(types['Centre sportif']['count'], 2)
        self.assertEqual(types['Centre sportif']['pct'], 66.7)
        ages = {d['label']: d['count'] for d in stats['repartition_age']}
        self.assertEqual(ages['50 ans et plus'], 1)
        self.assertEqual(ages['Pas encore en service'], 1)
        self.assertEqual(sum(ages.values()), 3)
        self.assertContains(response, 'Ancienneté des bâtiments')

    def test_dashboard_without_buildings(self):
        Batiment.objects.all().delete()
        response = self.client.get(reverse('Batiments:liste_batiment'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['stats']['total'], 0)
        self.assertIsNone(response.context['stats']['age_moyen'])

    def _intervention(self, **champs):
        return Intervention.objects.create(
            batiment=self.batiment, **{'nature': 'panne', 'date': timezone.localdate(), **champs})

    def test_risk_follows_history(self):
        depart = analyser([self.batiment])[0]
        self._intervention()
        self._intervention()
        apres_pannes = analyser([self.batiment])[0]
        self.assertGreater(apres_pannes['risque'], depart['risque'])
        self.assertIn('2 pannes en 2 ans', [r['texte'] for r in apres_pannes['raisons']])
        # Une vieille panne sort de la fenêtre de deux ans.
        ancienne = timezone.localdate() - datetime.timedelta(days=800)
        self.batiment.interventions.update(date=ancienne)
        self.assertEqual(analyser([self.batiment])[0]['risque'], depart['risque'])

    def test_maintenance_page_ranks_buildings(self):
        Batiment.objects.create(
            nom='Ancien gymnase', type='cs', adresse='Tunis', capacite=500,
            etat='mv', date=datetime.date(1950, 1, 1))
        response = self.client.get(reverse('Batiments:maintenance'))
        noms = [a['batiment'].nom for a in response.context['analyses']]
        self.assertEqual(noms, ['Ancien gymnase', 'Hotel de ville'])
        self.assertContains(response, 'simulés')

    def test_add_and_delete_intervention(self):
        url = reverse('Batiments:ajouter_intervention', args=[self.batiment.pk])
        demain = timezone.localdate() + datetime.timedelta(days=1)
        donnees = {'nature': 'panne', 'date': demain, 'cout': 500, 'description': ''}
        self.assertEqual(self.client.post(url, donnees).status_code, 400)
        response = self.client.post(url, {**donnees, 'date': '2024-05-01'}, follow=True)
        self.assertContains(response, 'Intervention enregistrée')
        intervention = self.batiment.interventions.get()
        suppression = reverse('Batiments:supprimer_intervention', args=[intervention.pk])
        self.assertEqual(self.client.get(suppression).status_code, 405)
        self.client.post(suppression)
        self.assertFalse(self.batiment.interventions.exists())

    def test_budget_plan(self):
        for index, (etat, devis) in enumerate([('mv', 40000), ('mv', 90000), ('m', None)]):
            Batiment.objects.create(
                nom=f'B{index}', type='cs', adresse='Tunis', capacite=200, etat=etat,
                devis_renovation=devis, date=datetime.date(1970, 1, 1))
        plan = planifier(Batiment.objects.all(), 50000)
        self.assertLessEqual(plan['depense'], 50000)
        self.assertEqual(plan['depense'] + plan['reste'], 50000)
        self.assertEqual(len(plan['plan']) + len(plan['attente']), 4)
        self.assertLess(plan['risque_apres'], plan['risque_avant'])
        self.assertGreaterEqual(plan['gain'], plan['gain_simple'])
        # Même avec un gros budget, un bâtiment à risque faible n'est pas rénové.
        for ligne in planifier(Batiment.objects.all(), 5_000_000)['plan']:
            if ligne['niveau']['code'] == 'faible':
                self.assertEqual(ligne['travaux']['code'], 'entretien')
        response = self.client.get(reverse('Batiments:budget_travaux'), {'budget': 50000})
        self.assertContains(response, 'Plan de travaux conseillé')

    def test_budget_optimum_matches_brute_force(self):
        alea = random.Random(1)
        for _ in range(60):
            groupes = [
                [{'cout': alea.randint(1, 60), 'valeur': alea.uniform(1, 90)}
                 for _ in range(alea.randint(0, 3))] for _ in range(4)
            ]
            budget = alea.randint(1, 150)
            retenus = [o for o in _optimiser(groupes, budget) if o]
            self.assertLessEqual(sum(o['cout'] for o in retenus), budget)
            meilleur = max(
                sum(o['valeur'] for o in combinaison if o)
                for combinaison in itertools.product(*[[None, *g] for g in groupes])
                if sum(o['cout'] for o in combinaison if o) <= budget
            )
            self.assertAlmostEqual(sum(o['valeur'] for o in retenus), meilleur, places=4)

    def test_budget_rejects_invalid_values(self):
        for valeur in ('', '0', '-5', 'abc', '10000001'):
            response = self.client.get(reverse('Batiments:budget_travaux'), {'budget': valeur})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn('resultat', response.context)

    def test_pages_without_model(self):
        with patch('BatimentsApp.ia.FICHIER', Path('absent.joblib')):
            for url in (
                reverse('Batiments:maintenance'),
                reverse('Batiments:budget_travaux') + '?budget=50000',
            ):
                self.assertContains(self.client.get(url), 'entrainer_maintenance')
            detail = self.client.get(reverse('Batiments:detail_batiment', args=[self.batiment.pk]))
            self.assertEqual(detail.status_code, 200)

    def test_new_pages_require_login(self):
        self.client.logout()
        for nom in ('maintenance', 'budget_travaux'):
            self.assertEqual(self.client.get(reverse(f'Batiments:{nom}')).status_code, 302)

    def test_back_button_to_building_list(self):
        for url in (
            reverse('Batiments:maintenance'),
            reverse('Batiments:budget_travaux'),
            reverse('Batiments:detail_batiment', args=[self.batiment.pk]),
        ):
            self.assertContains(self.client.get(url), 'Retour aux bâtiments')
