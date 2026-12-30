import csv
import re
from datetime import time
from io import BytesIO, StringIO
from unittest.mock import Mock, patch

from django.contrib import admin
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from utilisateurs.models import Utilisateur
from openpyxl import load_workbook

from .forms import TransportForm
from .lieux_tunisie import LIEUX_TUNISIE_TRIES
from .models import Transport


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

    def test_location_difference_error_is_rendered_under_destination(self):
        self.client.force_login(self.agent)
        data = self.transport_data()
        data['destination'] = 'Centre-ville'
        response = self.client.post(
            reverse('Transport:ajouter_transport'),
            data,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('destination', response.context['form'].errors)
        self.assertNotContains(response, 'class="alert error"')
        html = response.content.decode()
        destination_field = re.search(
            r'<label class="f">\s*<span>Destination <em>\*</em></span>.*?</label>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(destination_field)
        self.assertIn(
            'Le départ et la destination doivent être différents',
            destination_field.group(),
        )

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
        for numero_ligne in ('L01', '12', '5a', 'ab123c'):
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
            ('numeroLigne', 'FARAH'),
            ('matricule_vehicule', '12 TU 4567'),
        ):
            with self.subTest(field=field):
                form = TransportForm(data=self.transport_data(**{field: value}))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)
                if field == 'numeroLigne':
                    self.assertIn('format requis', form.errors[field][0].lower())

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
        self.assertIn('destination', form.errors)
        self.assertIn(
            'Le départ et la destination doivent être différents.',
            form.errors['destination'][0],
        )

    def test_locations_are_canonicalized_without_case_or_accent_sensitivity(self):
        form = TransportForm(data=self.transport_data(
            depart='ezzahra',
            destination='aeroport tunis-carthage',
        ))

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['depart'], 'Ezzahra')
        self.assertEqual(form.cleaned_data['destination'], 'Aéroport Tunis-Carthage')

    def test_locations_outside_tunisia_are_rejected(self):
        form = TransportForm(data=self.transport_data(depart='Paris'))

        self.assertFalse(form.is_valid())
        self.assertIn('depart', form.errors)

    def test_add_form_starts_with_blank_choices_and_no_day_selected(self):
        form = TransportForm()

        for field_name in ('type_vehicule', 'etat', 'depart', 'destination'):
            with self.subTest(field=field_name):
                self.assertEqual(form[field_name].value(), '')
                self.assertEqual(
                    tuple(form.fields[field_name].choices[0]),
                    ('', ''),
                )
                self.assertNotIn(
                    'Choisir',
                    str(form.fields[field_name].choices[0][1]),
                )
                option = re.search(
                    r'<option\b[^>]*value=""[^>]*>',
                    str(form[field_name]),
                ).group()
                self.assertIn('disabled', option)
                self.assertIn('hidden', option)
                self.assertIn('selected', option)
        lieux_depart = [
            valeur for valeur, _ in list(form.fields['depart'].choices)[1:]
        ]
        self.assertEqual(lieux_depart, list(LIEUX_TUNISIE_TRIES))
        self.assertEqual(form['jourdecirculation'].value(), [])
        jours_html = str(form['jourdecirculation'])
        self.assertEqual(jours_html.count('type="checkbox"'), 7)
        self.assertNotIn('checked', jours_html)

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
                        for erreur in form.errors['destination']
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
        self.assertIn('numeroLigne', form.errors)
        self.assertIn('transport identique', form.errors['numeroLigne'][0].lower())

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
                depart='Quartier Nord',
                heure_depart='08:30',
                heure_arrivee='09:30',
                jourdecirculation='lundi,mardi',
            ),
        })

        form = TransportForm(data=self.transport_data(
            jourdecirculation=['mardi'],
        ))
        self.assertFalse(form.is_valid())
        self.assertIn('matricule_vehicule', form.errors)
        self.assertIn(
            'véhicule est déjà affecté',
            form.errors['matricule_vehicule'][0].lower(),
        )

        form = TransportForm(data=self.transport_data(
            jourdecirculation=['mercredi'],
        ))
        self.assertTrue(form.is_valid(), form.errors)

    def test_vehicle_overlap_ignores_out_of_service_and_adjacent_slots(self):
        Transport.objects.create(**{
            **self.transport_data(
                numeroLigne='L02',
                matricule_vehicule='123 TU 4567',
                depart='Quartier Nord',
                heure_depart='08:30',
                heure_arrivee='09:30',
                etat='hors_service',
            ),
        })
        Transport.objects.create(**{
            **self.transport_data(
                numeroLigne='L03',
                depart='Quartier Nord',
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
        self.assertEqual(response.context['form']['depart'].value(), 'Centre-ville')
        self.assertEqual(response.context['form']['destination'].value(), 'Gare')
        selections = {
            'type_vehicule': 'Bus',
            'etat': 'disponible',
            'depart': 'Centre-ville',
            'destination': 'Gare',
        }
        for field_name, value in selections.items():
            option = re.search(
                rf'<option\b(?=[^>]*value="{re.escape(value)}")[^>]*>',
                str(response.context['form'][field_name]),
            ).group()
            self.assertIn('selected', option)
        for field_name in ('type_vehicule', 'etat', 'depart', 'destination'):
            option = re.search(
                r'<option\b[^>]*value=""[^>]*>',
                str(response.context['form'][field_name]),
            ).group()
            self.assertIn('disabled', option)
            self.assertIn('hidden', option)
            self.assertNotIn('selected', option)
        self.assertContains(response, 'Tous les jours')
        self.assertContains(response, 'data-jours-all')
        self.assertContains(response, '.jour-option input{accent-color:var(--blue)}')
        self.assertNotContains(response, 'jour-options-menu')
        self.assertNotContains(response, '<datalist')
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
            'depart': 'Tunis Centre',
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
            depart='Quartier Nord',
            destination='Port de La Goulette',
            type_vehicule='Taxi collectif',
            etat='maintenance',
            heure_depart='08:00',
            jourdecirculation='mardi',
        )
        third = self.create_transport(
            numeroLigne='L03',
            depart='Tunis Centre',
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

    def test_search_results_are_ranked_by_relevance_unless_sorted_by_hour(self):
        ligne = self.create_transport(
            numeroLigne='12',
            matricule_vehicule='888 TU 7777',
            depart='Sfax',
            heure_depart='10:00',
        )
        lieu = self.create_transport(
            numeroLigne='L02',
            matricule_vehicule='999 TU 8888',
            depart='12 Centre',
            heure_depart='09:00',
        )
        autre_champ = self.create_transport(
            numeroLigne='L03',
            matricule_vehicule='123 TU 4567',
            depart='Sousse',
            heure_depart='08:00',
        )

        response = self.client.get(reverse('Transport:liste_transports'), {'q': '12'})
        self.assertEqual(
            list(response.context['transports'].object_list),
            [ligne, lieu, autre_champ],
        )

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'q': '12', 'tri': 'heure'},
        )
        self.assertEqual(
            list(response.context['transports'].object_list),
            [autre_champ, lieu, ligne],
        )

    def test_ajax_search_returns_updated_filtered_content_and_exports(self):
        for numero in range(11):
            self.create_transport(
                numeroLigne=f'A{numero:02}',
                matricule_vehicule=f'{numero:03} TU 4567',
            )
        cible = self.create_transport(
            numeroLigne='Z99',
            matricule_vehicule='999 TU 1234',
        )

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'q': 'Z99'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total'], 1)
        self.assertEqual(list(response.context['transports'].object_list), [cible])
        self.assertEqual(response.context['statistiques']['total'], 1)
        self.assertContains(response, 'id="transport-results"')
        self.assertContains(
            response,
            f'href="{reverse("Transport:export_csv")}?q=Z99"',
        )

    def test_list_keeps_native_filter_and_pagination_fallbacks_with_ajax_history(self):
        for numero in range(11):
            self.create_transport(
                numeroLigne=f'L{numero + 13}',
                matricule_vehicule=f'{numero:03} TU 4567',
            )

        response = self.client.get(reverse('Transport:liste_transports'))

        self.assertContains(response, 'method="get"')
        self.assertContains(response, 'name="etat"')
        self.assertContains(response, 'name="type_vehicule"')
        self.assertContains(response, 'name="jour"')
        self.assertContains(response, 'name="tri"')
        self.assertContains(response, 'data-apply-transport-filters>Filtrer</button>')
        self.assertContains(
            response,
            f'href="{reverse("Transport:liste_transports")}" data-transport-reset',
        )
        self.assertContains(response, 'href="?page=2"')
        self.assertContains(response, "document.addEventListener('click'")
        self.assertContains(response, "document.addEventListener('submit'")
        self.assertContains(response, "window.addEventListener('popstate'")
        self.assertContains(response, 'window.history.pushState')
        self.assertContains(response, 'window.history.replaceState')
        self.assertContains(response, 'function urlRechercheInstantanee()')
        self.assertContains(response, 'new URLSearchParams(window.location.search)')
        self.assertContains(response, 'valeursFiltresEnAttente(form)')
        self.assertContains(response, 'declencheur.matches(\'[data-apply-transport-filters]\')')
        self.assertNotContains(response, "document.addEventListener('change'")

    def test_pagination_preserves_active_filters(self):
        lieux_depart = (
            'Tunis', 'Ariana', 'Ben Arous', 'Manouba', 'Nabeul', 'Zaghouan',
            'Bizerte', 'Béja', 'Jendouba', 'Le Kef', 'Siliana', 'Sousse',
        )
        for numero, depart in enumerate(lieux_depart):
            self.create_transport(
                numeroLigne=f'L{numero:02}',
                depart=depart,
                matricule_vehicule=f'{numero:03} TU 4567',
            )

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'q': 'L', 'page': 2},
        )

        self.assertEqual(response.context['page'].number, 2)
        self.assertEqual(response.context['page'].paginator.num_pages, 2)
        self.assertContains(response, 'href="?q=L&page=1"')

    def test_list_statistics_include_filtered_status_type_and_day_distributions(self):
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
            etat='maintenance',
        )

        response = self.client.get(
            reverse('Transport:liste_transports'),
            {'etat': 'disponible'},
        )

        self.assertContains(response, 'Répartition par jour')
        self.assertContains(response, 'Répartition par état')
        self.assertContains(response, '<span>Lundi</span><strong>1</strong>', html=True)
        self.assertContains(response, '<span>Mardi</span><strong>2</strong>', html=True)
        self.assertEqual(response.context['statistiques']['total'], 2)
        self.assertEqual(response.context['statistiques']['disponibles'], 2)
        self.assertEqual(response.context['statistiques']['maintenance'], 0)
        self.assertEqual(response.context['statistiques']['capacite_totale'], 100)
        self.assertEqual(response.context['statistiques']['types'][0]['libelle'], 'Bus')

    def test_all_exports_use_the_active_filters(self):
        self.create_transport(numeroLigne='L01')
        self.create_transport(numeroLigne='L02', depart='Quartier Nord')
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
                'depart': 'Tunis Centre',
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
            'depart': 'Tunis Centre',
            'destination': 'Gare',
            'capacite': 50,
            'heure_depart': time(8, 0),
            'heure_arrivee': time(9, 0),
            'jourdecirculation': 'lundi,mardi,mercredi,jeudi,vendredi,samedi,dimanche',
            'etat': 'disponible',
        }
        data.update(overrides)
        return Transport.objects.create(**data)

    def test_missing_model_shows_clear_message_and_preserves_parameters(self):
        params = {'jour': 'mardi', 'heure': '08:00', 'type_vehicule': 'Bus'}
        with patch('TransportApp.views.charger_modele_affluence', return_value=None):
            response = self.client.get(
                reverse('Transport:prediction_affluence'),
                params,
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Le modèle de prédiction est introuvable.')
        self.assertEqual(response.context['form']['jour'].value(), 'mardi')
        self.assertEqual(response.context['form']['heure'].value(), '08:00')
        self.assertEqual(response.context['form']['type_vehicule'].value(), 'Bus')

    def test_prediction_uses_selected_day_hour_and_vehicle_for_one_result(self):
        pipeline = Mock()
        pipeline.classes_ = ['Faible', 'Forte', 'Moyenne']
        pipeline.predict.return_value = ['Forte']
        pipeline.predict_proba.return_value = [[0.10, 0.70, 0.20]]
        with patch(
            'TransportApp.views.charger_modele_affluence',
            return_value={'pipeline': pipeline},
        ):
            response = self.client.get(
                reverse('Transport:prediction_affluence'),
                {'jour': 'mardi', 'heure': '08:00', 'type_vehicule': 'Train'},
            )

        self.assertEqual(response.status_code, 200)
        prediction = response.context['prediction']
        self.assertEqual(prediction['niveau'], 'Forte')
        self.assertEqual(prediction['confiance'], 0.7)
        self.assertEqual(prediction['confiance_pourcentage'], 70)
        self.assertEqual(prediction['libelle_jour'], 'Mardi')
        self.assertEqual(response.context['form']['jour'].value(), 'mardi')
        self.assertEqual(response.context['form']['heure'].value(), '08:00')
        self.assertEqual(response.context['form']['type_vehicule'].value(), 'Train')
        for field_name, value in (
            ('jour', 'mardi'),
            ('heure', '08:00'),
            ('type_vehicule', 'Train'),
        ):
            option = re.search(
                rf'<option\b(?=[^>]*value="{re.escape(value)}")[^>]*>',
                str(response.context['form'][field_name]),
            ).group()
            self.assertIn('selected', option)
        for field_name in ('jour', 'heure', 'type_vehicule'):
            option = re.search(
                r'<option\b[^>]*value=""[^>]*>',
                str(response.context['form'][field_name]),
            ).group()
            self.assertNotIn('selected', option)
        dataframe = pipeline.predict.call_args.args[0]
        self.assertEqual(
            list(dataframe.columns),
            ['day_of_week', 'hour', 'road_type'],
        )
        self.assertEqual(list(dataframe['day_of_week']), ['Tuesday'])
        self.assertEqual(list(dataframe['hour']), [8])
        self.assertEqual(list(dataframe['road_type']), ['RAYLI'])
        self.assertContains(response, 'Confiance du modèle')
        self.assertContains(
            response,
            '<th>Jour</th><th>Heure</th><th>Type de véhicule</th><th>Niveau</th><th>Confiance du modèle</th>',
            html=True,
        )
        self.assertContains(response, 'class="prediction-table"')
        self.assertContains(
            response,
            '<td>Mardi</td><td>08:00</td><td>Train</td><td><span class="badge affluence-forte">Forte</span></td><td><strong>70.0 %</strong></td>',
            html=True,
        )
        self.assertContains(response, '<strong>70.0 %</strong>', html=True)
        self.assertNotContains(response, 'taux de remplissage')

    def test_prediction_requires_three_valid_choices_and_refresh_is_blank(self):
        response = self.client.get(reverse('Transport:prediction_affluence'))
        self.assertEqual(response.status_code, 200)
        for field_name in ('jour', 'heure', 'type_vehicule'):
            self.assertEqual(response.context['form'][field_name].value(), '')
            self.assertTrue(response.context['form'].fields[field_name].required)
            option = re.search(
                r'<option\b[^>]*value=""[^>]*>',
                str(response.context['form'][field_name]),
            ).group()
            self.assertIn('disabled', option)
            self.assertIn('hidden', option)
            self.assertIn('selected', option)
        self.assertContains(
            response,
            '<span class="prediction-label">Heure de départ <em>*</em></span>',
        )
        self.assertContains(response, 'Choisissez un jour, une heure de départ')
        heures = [
            value
            for value, _ in response.context['form'].fields['heure'].choices
            if value
        ]
        self.assertEqual(
            heures,
            [f'{heure:02}:00' for heure in range(24)],
        )
        self.assertContains(
            response,
            f'href="{reverse("Transport:prediction_affluence")}">Actualiser</a>',
        )

        with patch(
            'TransportApp.views.charger_modele_affluence',
        ) as charger_modele:
            response = self.client.get(
                reverse('Transport:prediction_affluence'),
                {'jour': 'lundi', 'heure': '24:00', 'type_vehicule': 'Bus'},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)
        self.assertIsNone(response.context['prediction'])
        charger_modele.assert_not_called()

    def test_prediction_buttons_are_removed_from_list_and_detail(self):
        transport = self.create_transport()
        prediction_url = (
            f'{reverse("Transport:prediction_affluence")}?transport={transport.pk}'
        )

        response = self.client.get(reverse('Transport:liste_transports'))
        self.assertContains(response, 'Prédiction d’affluence')
        self.assertNotContains(response, prediction_url)
        response = self.client.get(
            reverse('Transport:detail_transport', args=[transport.pk]),
        )
        self.assertNotContains(response, prediction_url)
        self.assertNotContains(
            response,
            reverse('Transport:modifier_transport', args=[transport.pk]),
        )
        self.assertContains(response, reverse('Transport:liste_transports'))

    def test_prediction_page_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse('Transport:prediction_affluence'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/utilisateurs/?next=', response.url)
