import csv
import re
import tempfile
from datetime import date, time, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib import admin
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from utilisateurs.models import Utilisateur
from openpyxl import load_workbook

from .affluence import construire_caracteristiques
from .forms import TransportForm
from .models import HistoriqueTrajet, Transport


class TransportIntegrationTests(TestCase):
    def setUp(self):
        self.agent = Utilisateur.objects.create_user(
            email='transport-agent@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='Transport',
        )

    def transport_data(self, numero_ligne='12'):
        return {
            'numeroLigne': numero_ligne,
            'matricule_vehicule': '123TU4567',
            'type_vehicule': 'Bus',
            'depart': 'Centre-ville',
            'destination': 'Gare',
            'capacite': 50,
            'heure_depart': '08:00',
            'heure_arrivee': '09:00',
            'jourdecirculation': 'lundi',
            'etat': 'disponible',
        }

    def test_authenticated_agents_can_create_transports_with_all_requested_fields(self):
        self.client.force_login(self.agent)

        response = self.client.post(
            reverse('Transport:ajouter_transport'),
            self.transport_data(),
        )

        self.assertRedirects(response, reverse('Transport:liste_transports'))
        transport = Transport.objects.get(numeroLigne='12')
        self.assertEqual(transport.matricule_vehicule, '123 TU 4567')
        self.assertEqual(transport.type_vehicule, 'Bus')
        self.assertEqual(transport.capacite, 50)
        self.assertEqual(str(transport.heure_depart), '08:00:00')
        self.assertEqual(str(transport.heure_arrivee), '09:00:00')
        self.assertEqual(transport.jourdecirculation, 'lundi')
        self.assertEqual(transport.liste_jours, ['lundi'])
        self.assertEqual(transport.get_jourdecirculation_display(), 'Lundi')

        response = self.client.get(reverse('Transport:liste_transports'))
        self.assertContains(response, '123 TU 4567')
        self.assertContains(response, 'Bus')
        self.assertContains(response, 'Lundi')
        self.assertContains(response, reverse('Transport:detail_transport', args=[transport.pk]))

    def test_authenticated_agents_can_consult_transport_details(self):
        self.client.force_login(self.agent)
        transport = Transport.objects.create(**self.transport_data())

        response = self.client.get(
            reverse('Transport:detail_transport', args=[transport.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '123TU4567')
        self.assertContains(response, 'Bus')
        self.assertContains(response, '50 places')
        self.assertContains(response, '08:00')
        self.assertContains(response, '09:00')
        self.assertContains(response, 'Lundi')

    def test_arrival_time_must_be_after_departure_time(self):
        self.client.force_login(self.agent)

        for numero_ligne, heure_arrivee in [('40', '07:59'), ('41', '08:00')]:
            data = self.transport_data(numero_ligne)
            data['heure_arrivee'] = heure_arrivee
            response = self.client.post(
                reverse('Transport:ajouter_transport'),
                data,
            )

            self.assertEqual(response.status_code, 200)
            self.assertIn('heure_arrivee', response.context['form'].errors)
            self.assertFalse(Transport.objects.filter(numeroLigne=numero_ligne).exists())

    def test_invalid_vehicle_type_is_rejected(self):
        self.client.force_login(self.agent)
        data = self.transport_data()
        data['type_vehicule'] = 'Avion'

        response = self.client.post(reverse('Transport:ajouter_transport'), data)

        self.assertEqual(response.status_code, 200)
        self.assertIn('type_vehicule', response.context['form'].errors)
        self.assertFalse(Transport.objects.filter(numeroLigne='12').exists())

class Sprint2TransportTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user(
            email='testsprint2@example.com',
            password='x12345678',
            nom='Test',
            prenom='Sprint',
        ))

    def test_liste_avec_filtres_et_tri(self):
        r = self.client.get(reverse('Transport:liste_transports'), {'q': 'L', 'tri': 'heure'})
        self.assertEqual(r.status_code, 200)

    def test_export_csv(self):
        r = self.client.get(reverse('Transport:export_csv'))
        self.assertEqual(r.status_code, 200)
        self.assertIn('text/csv', r['Content-Type'])

    def test_export_excel(self):
        r = self.client.get(reverse('Transport:export_excel'))
        self.assertEqual(r.status_code, 200)

    def test_export_pdf(self):
        r = self.client.get(reverse('Transport:export_pdf'))
        self.assertEqual(r['Content-Type'], 'application/pdf')

    def test_statistiques(self):
        r = self.client.get(reverse('Transport:statistiques'))
        self.assertEqual(r.status_code, 200)


class TransportFormValidationTests(TestCase):
    def transport_data(self, **overrides):
        data = {
            'numeroLigne': '12',
            'matricule_vehicule': '123TU4567',
            'type_vehicule': 'Bus',
            'depart': 'Centre-ville',
            'destination': 'Gare',
            'capacite': 50,
            'heure_depart': '08:00',
            'heure_arrivee': '09:00',
            'jourdecirculation': ['lundi'],
            'etat': 'disponible',
        }
        data.update(overrides)
        return data

    def test_required_fields_and_multiple_days(self):
        for field in self.transport_data():
            with self.subTest(field=field):
                data = self.transport_data()
                del data[field]
                form = TransportForm(data=data)
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)
                self.assertIn('obligatoire', form.errors[field][0].lower())
        form = TransportForm(data=self.transport_data(
            jourdecirculation=['lundi', 'mercredi'],
        ))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data['jourdecirculation'],
            'lundi,mercredi',
        )

    def test_line_vehicle_and_text_fields_are_normalized(self):
        form = TransportForm(data=self.transport_data(
            numeroLigne=' l01 ',
            matricule_vehicule='123 tu 4567',
            depart=' Centre-ville ',
            type_vehicule=' Bus ',
            jourdecirculation=[' lundi ', ' mercredi '],
            etat=' disponible ',
        ))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['numeroLigne'], 'L01')
        self.assertEqual(form.cleaned_data['matricule_vehicule'], '123 TU 4567')
        self.assertEqual(form.cleaned_data['depart'], 'Centre-ville')
        self.assertEqual(form.cleaned_data['type_vehicule'], 'Bus')
        self.assertEqual(form.cleaned_data['jourdecirculation'], 'lundi,mercredi')
        self.assertEqual(form.cleaned_data['etat'], 'disponible')

    def test_supported_line_number_formats_are_accepted(self):
        for numero_ligne in ('12', '5a'):
            with self.subTest(numero_ligne=numero_ligne):
                form = TransportForm(data=self.transport_data(
                    numeroLigne=numero_ligne,
                ))
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(
                    form.cleaned_data['numeroLigne'],
                    numero_ligne.upper(),
                )

    def test_invalid_line_and_vehicle_formats_are_rejected(self):
        for field, value in (
            ('numeroLigne', '5-A'),
            ('matricule_vehicule', '12 TU 4567'),
        ):
            with self.subTest(field=field):
                form = TransportForm(data=self.transport_data(**{field: value}))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_default_field_errors_are_in_french(self):
        form = TransportForm(data=self.transport_data(
            type_vehicule='Avion',
            etat='inconnu',
            jourdecirculation=['jamais'],
            capacite='invalide',
            heure_depart='midi',
        ))

        self.assertFalse(form.is_valid())
        for field in (
            'type_vehicule',
            'etat',
            'jourdecirculation',
            'capacite',
            'heure_depart',
        ):
            with self.subTest(field=field):
                self.assertTrue(form.errors[field])
                self.assertNotIn('this field', str(form.errors[field]).lower())
                self.assertNotIn('select a valid', str(form.errors[field]).lower())

    def test_locations_require_two_characters_and_a_letter(self):
        for field, value in (
            ('depart', 'A'),
            ('depart', '12'),
            ('destination', 'B'),
            ('destination', '34'),
        ):
            with self.subTest(field=field, value=value):
                form = TransportForm(data=self.transport_data(**{field: value}))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_locations_must_differ_case_insensitively(self):
        form = TransportForm(data=self.transport_data(destination='centre-VILLE'))

        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors())

    def test_arrival_must_follow_departure(self):
        form = TransportForm(data=self.transport_data(heure_arrivee='08:00'))

        self.assertFalse(form.is_valid())
        self.assertIn('heure_arrivee', form.errors)

    def test_arrival_error_is_shown_with_other_clean_errors(self):
        for overrides in (
            {'destination': 'Centre-ville'},
            {'jourdecirculation': []},
            {'destination': 'Centre-ville', 'jourdecirculation': []},
        ):
            with self.subTest(overrides=overrides):
                form = TransportForm(data=self.transport_data(
                    heure_arrivee='08:00',
                    **overrides,
                ))

                self.assertFalse(form.is_valid())
                self.assertIn('heure_arrivee', form.errors)
                if overrides.get('destination') == 'Centre-ville':
                    self.assertTrue(any(
                        'doivent être différents' in erreur
                        for erreur in form.non_field_errors()
                    ))
                if 'jourdecirculation' in overrides:
                    self.assertIn('jourdecirculation', form.errors)

    def test_capacity_limits_match_each_vehicle_type(self):
        for type_vehicule, maximum in TransportForm.CAPACITES_MAXIMALES.items():
            with self.subTest(type_vehicule=type_vehicule):
                valid_form = TransportForm(data=self.transport_data(
                    type_vehicule=type_vehicule,
                    capacite=maximum,
                ))
                self.assertTrue(valid_form.is_valid(), valid_form.errors)
                invalid_form = TransportForm(data=self.transport_data(
                    type_vehicule=type_vehicule,
                    capacite=maximum + 1,
                ))
                self.assertFalse(invalid_form.is_valid())
                self.assertIn('capacite', invalid_form.errors)

    def test_capacity_must_be_at_least_one(self):
        form = TransportForm(data=self.transport_data(capacite=0))

        self.assertFalse(form.is_valid())
        self.assertIn('capacite', form.errors)

    def test_duplicate_line_departure_time_and_shared_day_are_rejected(self):
        Transport.objects.create(**{
            **self.transport_data(jourdecirculation='lundi,mardi'),
            'matricule_vehicule': '999 ZZ 8888',
        })

        form = TransportForm(data=self.transport_data(
            jourdecirculation=['mardi', 'mercredi'],
        ))

        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors())

    def test_duplicate_rule_ignores_nonshared_days_and_out_of_service(self):
        Transport.objects.create(**{
            **self.transport_data(jourdecirculation='mardi'),
            'matricule_vehicule': '999 ZZ 8888',
        })
        Transport.objects.create(**{
            **self.transport_data(jourdecirculation='lundi', etat='hors_service'),
            'matricule_vehicule': '888 ZZ 9999',
        })

        form = TransportForm(data=self.transport_data())

        self.assertTrue(form.is_valid(), form.errors)

    def test_vehicle_overlap_is_rejected_only_for_shared_days(self):
        Transport.objects.create(**{
            **self.transport_data(
                numeroLigne='L02',
                matricule_vehicule='123 TU 4567',
                depart='Quartier',
                heure_depart='08:30',
                heure_arrivee='09:30',
                jourdecirculation='lundi,mardi',
            ),
        })

        form = TransportForm(data=self.transport_data(
            jourdecirculation=['mardi'],
        ))
        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors())

        form = TransportForm(data=self.transport_data(
            jourdecirculation=['mercredi'],
        ))
        self.assertTrue(form.is_valid(), form.errors)

    def test_vehicle_overlap_ignores_out_of_service_and_adjacent_slots(self):
        Transport.objects.create(**{
            **self.transport_data(
                numeroLigne='L02',
                matricule_vehicule='123 TU 4567',
                depart='Quartier',
                heure_depart='08:30',
                heure_arrivee='09:30',
                etat='hors_service',
            ),
        })
        Transport.objects.create(**{
            **self.transport_data(
                numeroLigne='L03',
                depart='Quartier',
                matricule_vehicule='999 ZZ 8888',
                heure_depart='09:00',
                heure_arrivee='10:00',
            ),
        })

        form = TransportForm(data=self.transport_data())

        self.assertTrue(form.is_valid(), form.errors)

    def test_editing_a_transport_ignores_itself_in_conflict_checks(self):
        transport = Transport.objects.create(**self.transport_data(
            jourdecirculation='lundi',
        ))

        form = TransportForm(
            data=self.transport_data(jourdecirculation=['lundi']),
            instance=transport,
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_edit_form_prefills_days_and_times(self):
        agent = Utilisateur.objects.create_user(
            email='transport-edit@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='Transport',
        )
        transport = Transport.objects.create(**self.transport_data(
            jourdecirculation='lundi,mercredi',
        ))
        self.client.force_login(agent)

        response = self.client.get(
            reverse('Transport:modifier_transport', args=[transport.pk]),
        )

        self.assertContains(
            response,
            'value="lundi" id="id_jourdecirculation_0" checked',
        )
        self.assertContains(
            response,
            'value="mercredi" id="id_jourdecirculation_2" checked',
        )
        self.assertContains(
            response,
            'name="heure_depart" value="08:00:00" class="input" required',
        )
        self.assertContains(
            response,
            'name="heure_arrivee" value="09:00:00" class="input" required',
        )
        self.assertContains(response, '<span>Heure de départ <em>*</em></span>')
        self.assertContains(response, '<span>Jours de circulation <em>*</em></span>')


class TransportSprintOneAndTwoTests(TestCase):
    def setUp(self):
        agent = get_user_model().objects.create_user(
            email='transport-sprints@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='Transport',
        )
        self.client.force_login(agent)

    def create_transport(self, **overrides):
        data = {
            'numeroLigne': 'L01',
            'matricule_vehicule': '123 TU 4567',
            'type_vehicule': 'Bus',
            'depart': 'Centre',
            'destination': 'Gare',
            'capacite': 50,
            'heure_depart': '09:00',
            'heure_arrivee': '10:00',
            'jourdecirculation': 'lundi,mardi',
            'etat': 'disponible',
        }
        data.update(overrides)
        return Transport.objects.create(**data)

    def test_search_filters_and_sorting_cover_transport_fields(self):
        first = self.create_transport()
        self.create_transport(
            numeroLigne='L02',
            depart='Quartier',
            destination='Port',
            type_vehicule='Taxi collectif',
            etat='maintenance',
            heure_depart='08:00',
            jourdecirculation='mardi',
        )
        third = self.create_transport(
            numeroLigne='L03',
            depart='Centre',
            destination='Gare',
            etat='hors_service',
            heure_depart='07:00',
            jourdecirculation='mercredi',
        )

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {
                'q': 'Gare',
                'etat': 'disponible',
                'type_vehicule': 'Bus',
                'jour': 'lundi',
            },
        )
        self.assertEqual(response.context['total'], 1)
        self.assertEqual(list(response.context['transports'].object_list), [first])

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'q': 'L03'},
        )
        self.assertEqual(list(response.context['transports'].object_list), [third])

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'tri': 'heure'},
        )
        self.assertEqual(
            [transport.numeroLigne for transport in response.context['transports']],
            ['L03', 'L02', 'L01'],
        )

    def test_pagination_preserves_active_filters(self):
        for numero in range(12):
            self.create_transport(
                numeroLigne=f'L{numero:02}',
                depart=f'Arrêt {numero}',
                matricule_vehicule=f'{numero:03} TU 4567',
            )

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'q': 'L', 'page': 2},
        )

        self.assertEqual(response.context['page'].number, 2)
        self.assertEqual(response.context['page'].paginator.num_pages, 2)
        self.assertContains(response, 'href="?q=L&page=1"')

    def test_statistics_include_day_and_line_distributions(self):
        self.create_transport(numeroLigne='L01')
        self.create_transport(
            numeroLigne='L01',
            matricule_vehicule='999 TU 8888',
            jourdecirculation='mardi,mercredi',
        )
        self.create_transport(
            numeroLigne='L02',
            matricule_vehicule='888 TU 9999',
            jourdecirculation='mercredi',
        )

        response = self.client.get(reverse('Transport:statistiques'))

        self.assertContains(response, 'Répartition par jour')
        self.assertContains(response, 'Répartition par ligne')
        self.assertContains(response, '<td>Lundi</td><td>1</td>', html=True)
        self.assertContains(response, '<td>Mardi</td><td>2</td>', html=True)
        self.assertContains(response, '<td>Mercredi</td><td>2</td>', html=True)
        self.assertContains(response, '<td>L01</td><td>2</td>', html=True)
        self.assertContains(response, '<td>L02</td><td>1</td>', html=True)

    def test_all_exports_use_the_active_filters(self):
        self.create_transport(numeroLigne='L01')
        self.create_transport(numeroLigne='L02', depart='Quartier')
        params = {'q': 'L01'}

        csv_response = self.client.get(reverse('Transport:export_csv'), params)
        self.assertEqual(csv_response.status_code, 200)
        rows = list(csv.reader(
            StringIO(csv_response.content.decode('utf-8-sig')),
            delimiter=';',
        ))
        self.assertEqual(len(rows), 2)
        self.assertIn('L01', rows[1])

        excel_response = self.client.get(reverse('Transport:export_excel'), params)
        workbook = load_workbook(BytesIO(excel_response.content), read_only=True)
        self.assertEqual(workbook.active.max_row, 2)
        self.assertIn('L01', [cell.value for cell in workbook.active[2]])

        pdf_response = self.client.get(reverse('Transport:export_pdf'), params)
        self.assertEqual(pdf_response['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_response.content.startswith(b'%PDF'))
        media_box = re.search(rb'/MediaBox\s+\[([^\]]+)\]', pdf_response.content)
        self.assertIsNotNone(media_box)
        width, height = (float(value) for value in media_box.group(1).split()[-2:])
        self.assertGreater(width, height)

    def test_crud_edit_and_delete(self):
        transport = self.create_transport()

        response = self.client.post(
            reverse('Transport:modifier_transport', args=[transport.pk]),
            {
                'numeroLigne': 'L09',
                'matricule_vehicule': '123 TU 4567',
                'type_vehicule': 'Bus',
                'depart': 'Centre',
                'destination': 'Gare',
                'capacite': '50',
                'heure_depart': '09:00',
                'heure_arrivee': '10:00',
                'jourdecirculation': ['lundi', 'mardi'],
                'etat': 'disponible',
            },
        )
        self.assertRedirects(response, reverse('Transport:liste_transports'))
        transport.refresh_from_db()
        self.assertEqual(transport.numeroLigne, 'L09')

        response = self.client.post(
            reverse('Transport:supprimer_transport', args=[transport.pk]),
        )
        self.assertRedirects(response, reverse('Transport:liste_transports'))
        self.assertFalse(Transport.objects.filter(pk=transport.pk).exists())

    def test_transport_is_registered_in_admin(self):
        self.assertTrue(admin.site.is_registered(Transport))


class AffluencePredictionTests(TestCase):
    def setUp(self):
        agent = get_user_model().objects.create_user(
            email='transport-prediction@example.com',
            password='SecureTestPass123!',
            nom='Agent',
            prenom='Transport',
        )
        self.client.force_login(agent)

    def create_transport(self, **overrides):
        data = {
            'numeroLigne': 'L01',
            'matricule_vehicule': '123 TU 4567',
            'type_vehicule': 'Bus',
            'depart': 'Centre',
            'destination': 'Gare',
            'capacite': 50,
            'heure_depart': time(8, 0),
            'heure_arrivee': time(9, 0),
            'jourdecirculation': 'lundi,mardi,mercredi,jeudi,vendredi,samedi,dimanche',
            'etat': 'disponible',
        }
        data.update(overrides)
        return Transport.objects.create(**data)

    def add_history(self, transport, numero_ligne=None, date_trajet=None):
        return HistoriqueTrajet.objects.create(
            transport=transport,
            numero_ligne=numero_ligne or transport.numeroLigne,
            destination=transport.destination,
            date=date_trajet or date.today() - timedelta(days=7),
            heure=transport.heure_depart,
            nb_passagers=40,
            capacite=50,
        )

    def test_history_features_exclude_same_day_and_future_records(self):
        historiques = [
            SimpleNamespace(
                pk=1,
                numero_ligne='L01',
                destination='Gare',
                date=date(2026, 1, 1),
                heure=time(8, 0),
                nb_passagers=40,
                capacite=50,
            ),
            SimpleNamespace(
                pk=2,
                numero_ligne='L01',
                destination='Gare',
                date=date(2026, 1, 1),
                heure=time(9, 0),
                nb_passagers=10,
                capacite=50,
            ),
            SimpleNamespace(
                pk=3,
                numero_ligne='L01',
                destination='Gare',
                date=date(2026, 1, 2),
                heure=time(8, 0),
                nb_passagers=20,
                capacite=50,
            ),
        ]

        caracteristiques, _, _ = construire_caracteristiques(historiques)

        self.assertEqual(caracteristiques[0]['moyenne_ligne'], 0)
        self.assertEqual(caracteristiques[1]['moyenne_ligne'], 0)
        self.assertEqual(caracteristiques[2]['moyenne_ligne'], 0.5)

    def test_missing_model_and_missing_line_history_show_clear_messages(self):
        transport = self.create_transport()
        self.add_history(transport, numero_ligne='AUTRE')
        params = {
            'ligne': transport.numeroLigne,
            'jour': Transport.JOUR_CIRCULATION_CHOICES[date.today().weekday()][0],
        }

        with patch('TransportApp.views.charger_modele_affluence', return_value=None):
            response = self.client.get(
                reverse('Transport:prediction_affluence'),
                params,
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Aucune donnée historique disponible')

        HistoriqueTrajet.objects.all().delete()
        self.add_history(transport)
        with patch('TransportApp.views.charger_modele_affluence', return_value=None):
            response = self.client.get(
                reverse('Transport:prediction_affluence'),
                params,
            )

        self.assertContains(response, 'modèle de prédiction n’est pas encore entraîné')

    def test_prediction_classifies_and_highlights_high_affluence(self):
        jour = Transport.JOUR_CIRCULATION_CHOICES[date.today().weekday()][0]
        transports = []
        for index, heure in enumerate((time(7, 0), time(8, 0), time(9, 0), time(10, 0))):
            transport = self.create_transport(
                matricule_vehicule=f'{index + 1:03} TU 4567',
                heure_depart=heure,
                heure_arrivee=time(heure.hour + 1, 0),
                jourdecirculation=jour,
            )
            self.add_history(transport)
            transports.append(transport)

        pipeline = Mock()
        pipeline.predict.return_value = [0.49, 0.50, 0.80, 0.81]
        with patch(
            'TransportApp.views.charger_modele_affluence',
            return_value={'pipeline': pipeline},
        ):
            response = self.client.get(
                reverse('Transport:prediction_affluence'),
                {'ligne': 'L01', 'jour': jour},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [prediction['niveau'] for prediction in response.context['predictions']],
            ['Faible', 'Moyenne', 'Moyenne', 'Forte'],
        )
        self.assertTrue(response.context['predictions'][-1]['forte_affluence'])
        self.assertContains(response, 'class="forte-affluence"')
        self.assertContains(response, 'données historiques simulées')
        self.assertEqual(len(pipeline.predict.call_args.args[0]), len(transports))

    def test_prediction_page_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse('Transport:prediction_affluence'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/utilisateurs/?next=', response.url)

    def test_history_generation_is_repeatable_and_model_training_is_chronological(self):
        self.create_transport()

        call_command('generer_historique')
        first_history = list(
            HistoriqueTrajet.objects.order_by('date').values_list(
                'date',
                'nb_passagers',
            )
        )
        call_command('generer_historique')
        second_history = list(
            HistoriqueTrajet.objects.order_by('date').values_list(
                'date',
                'nb_passagers',
            )
        )
        self.assertGreater(len(first_history), 150)
        self.assertEqual(second_history, first_history)

        from TransportApp.management.commands import entrainer_affluence

        with tempfile.TemporaryDirectory() as dossier:
            model_path = Path(dossier) / 'affluence_model.joblib'
            with patch.object(entrainer_affluence, 'MODEL_PATH', model_path):
                call_command('entrainer_affluence')
            self.assertTrue(model_path.is_file())