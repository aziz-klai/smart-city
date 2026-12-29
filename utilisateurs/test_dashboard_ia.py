from datetime import datetime, timedelta
from .services.ia.calendrier import TUNIS
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .models import AlerteConnexion, JournalConnexion, Utilisateur
from django.utils import timezone

from .services.ia.dashboard import activite, incidents, prevision_dashboard, securite_demo
from .services.ia.demo import simuler_connexion_inhabituelle


@override_settings(AI_DEMO_MODE=True)
class TableauIATests(SimpleTestCase):
    def setUp(self):
        self.date = datetime(2026, 12, 26, 9, tzinfo=TUNIS)
        self.historique = [
            dict(profil_id='test', date_heure=self.date - timedelta(days=i),
                 navigateur='Firefox', ip_pseudonym='connue', succes=True, echecs_recents=0)
            for i in range(10, -1, -1)
        ]

    @patch('utilisateurs.services.ia.dashboard.timezone.now')
    def test_journees_completes(self, horloge):
        horloge.return_value = self.date
        modele = Mock()
        modele.predict.return_value = [2]
        resultat = activite({'modele': modele}, self.historique, True)
        self.assertEqual(resultat['demain'].hour, 0)
        self.assertEqual(resultat['demain'].date(), self.date.date() + timedelta(days=1))
        self.assertEqual(resultat['chart']['jours'], [0, 22, 22, 22, 22, 22, 10])
        self.assertEqual(resultat['chart']['heures'], [0] * 24)
        self.assertIsNone(resultat['pic'])
        self.assertEqual(resultat['total_modele'], 48)
        self.assertTrue(resultat['fermeture'])
        self.assertEqual(resultat['debut'].weekday(), 6)

    @patch('utilisateurs.services.ia.dashboard.timezone.now')
    def test_minuit_tunis(self, horloge):
        modele = Mock()
        modele.predict.return_value = [1.3]
        for i in (70, 71, 72):
            instant = self.date.replace(hour=0) + timedelta(days=i)
            horloge.return_value = instant.astimezone(__import__('datetime').timezone.utc)
            p = prevision_dashboard({'modele': modele}, self.historique, True)
            self.assertEqual(p['chart']['dates'], [(instant.date()+timedelta(days=j)).isoformat() for j in range(1,8)])
            self.assertGreater(p['debut'], instant)
            self.assertEqual(p['debut'].weekday(), 6)
            self.assertEqual(p['fermeture'], i == 70)
            self.assertTrue(all(isinstance(h, int) for h in p['chart']['heures']))

    def test_dimanche_seul_sans_alerte(self):
        from .services.ia.anomaly import analyser_evenement
        modele = Mock()
        modele.decision_function.return_value = [-1]
        modele.predict.return_value = [-1]
        courant = dict(self.historique[-1], date_heure=self.date + timedelta(days=1))
        resultat = analyser_evenement({'modele': modele}, courant, self.historique)
        self.assertFalse(resultat['anomalie'])
        self.assertIn('Dimanche', resultat['indices'][0])
        self.assertEqual(resultat['niveau_risque'], 'modere')

    def test_regroupement_sans_perte(self):
        lignes = [
            dict(identifiant='test', ip=ip, navigateur='Firefox', indices=[],
                 date_heure=self.date + timedelta(minutes=m), echecs=3, niveau_risque='modere')
            for m, ip in [(0, 'a'), (3, 'a'), (4, 'b'), (20, 'a')]
        ]
        tentatives = [
            dict(self.historique[-1], date_heure=ligne['date_heure'],
                 ip_pseudonym=ligne['ip'], succes=False)
            for ligne in lignes
        ]
        groupes = incidents(self.historique[:-1] + tentatives, lignes, True)
        self.assertEqual([len(g['tentatives']) for g in groupes], [1, 1, 2])
        self.assertEqual(groupes[-1]['habitude'], '09 h')

    @patch('utilisateurs.services.ia.demo.charger_modele')
    @patch('utilisateurs.services.ia.demo.charger_evenements_demo')
    def test_scenarios_sans_acces_base_et_sans_verdict_force(self, charger, modele):
        charger.return_value = self.historique
        detecteur = Mock()
        modele.return_value = {'modele': detecteur}
        detecteur.decision_function.return_value = [0.1]
        detecteur.predict.return_value = [1]
        habituel = simuler_connexion_inhabituelle('test', 'habituelle')
        self.assertEqual(habituel['date_heure'].hour, 9)
        self.assertEqual(detecteur.predict.call_args.args[0][0][:4], [0, 0, 0, 0])
        autre = simuler_connexion_inhabituelle('test', 'inhabituelle')
        self.assertEqual(autre['date_heure'].hour, 3)
        self.assertEqual(detecteur.predict.call_args.args[0][0][:4], [6, 3, 1, 1])
        self.assertFalse(autre['anomalie'])
        self.assertEqual(detecteur.predict.call_count, 2)


    @patch('utilisateurs.services.ia.dashboard.activite')
    def test_cache_prevision_sources_donnees_modele_et_heure(self, calcul):
        bundle = {'modele': object()}
        with patch('utilisateurs.services.ia.dashboard.timezone.now', return_value=self.date) as horloge:
            for demo in (True, False, True, False):
                prevision_dashboard(bundle, self.historique, demo)
            self.assertEqual(calcul.call_count, 2)
            modifie = [*self.historique[:-1], dict(self.historique[-1], succes=False)]
            prevision_dashboard(bundle, modifie, False)
            prevision_dashboard(bundle, modifie, True)
            self.assertEqual(calcul.call_count, 4)
            bundle['modele'] = object()
            prevision_dashboard(bundle, modifie, True)
            self.assertEqual(calcul.call_count, 5)
            horloge.return_value += timedelta(hours=1)
            prevision_dashboard(bundle, modifie, True)
            self.assertEqual(calcul.call_count, 6)

    @patch('utilisateurs.services.ia.dashboard.anomalies_predit', return_value=[])
    def test_reutilisation_et_invalidation_securite(self, analyse):
        bundle = {'modele': object()}
        with patch('utilisateurs.services.ia.dashboard.timezone.localdate', return_value=self.date.date()) as jour:
            for _ in range(2):
                securite_demo(bundle, self.historique)
            self.assertEqual(analyse.call_count, 1)
            securite_demo(bundle, self.historique[:-1])
            bundle['modele'] = object()
            securite_demo(bundle, self.historique[:-1])
            jour.return_value += timedelta(days=1)
            securite_demo(bundle, self.historique[:-1])
            self.assertEqual(analyse.call_count, 4)

    @patch('utilisateurs.services.ia.demo.chemin_dataset_demo')
    def test_relecture_fichier_modifie(self, chemin):
        from io import StringIO
        from .services.ia.demo import charger_evenements_demo
        fichier = chemin.return_value
        fichier.stat.return_value.st_mtime_ns = 1
        fichier.open.side_effect = lambda **kwargs: StringIO('')
        charger_evenements_demo()
        charger_evenements_demo()
        self.assertEqual(fichier.open.call_count, 1)
        fichier.stat.return_value.st_mtime_ns = 2
        charger_evenements_demo()
        self.assertEqual(fichier.open.call_count, 2)


class AlertesTempsReelTests(TestCase):
    @patch('utilisateurs.views.charger_modele', return_value={})
    def test_statut_actualise_sans_cache(self, charger):
        admin = Utilisateur.objects.create(email='admin-ia@example.org', is_staff=True)
        self.client.force_login(admin)
        connexion = JournalConnexion.objects.create(succes=False, score_anomalie=-0.2)
        alerte = AlerteConnexion.objects.create(connexion=connexion)
        url = reverse('utilisateurs:ia_dashboard') + '?source=reel&onglet=securite'
        self.assertEqual(self.client.get(url).context['alertes_non_traitees'], 1)
        alerte.statut = AlerteConnexion.Statut.TRAITEE
        alerte.save(update_fields=['statut'])
        self.assertEqual(self.client.get(url).context['alertes_non_traitees'], 0)


@override_settings(AI_DEMO_MODE=True)
class NotificationsIATests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create(email='demo-admin@example.org', is_staff=True)
        with patch('utilisateurs.signals._analyser_tentative'):
            self.client.force_login(self.admin)
        self.simulation = reverse('utilisateurs:simuler_ia')
        self.action = reverse('utilisateurs:alerte_demo')
        self.compteur = reverse('utilisateurs:compteur_ia')
        self.etat = reverse('utilisateurs:etat_ia')
        self.payload = {'profil_id': 'agent_demo_001', 'scenario': 'inhabituelle'}

    def test_isolation_et_traitement(self):
        from django.test import Client
        autre = Client()
        with patch('utilisateurs.signals._analyser_tentative'):
            autre.force_login(self.admin)
        alerte = AlerteConnexion.objects.create(connexion=JournalConnexion.objects.create(succes=False))
        avant = list(JournalConnexion.objects.values())
        for action, statut in [('confirmee', 'Anomalie confirmée'), ('fausse_alerte', 'Fausse alerte')]:
            with patch('utilisateurs.views.executer_simulation') as analyse:
                analyse.return_value = dict(profil_id='agent_demo_001', date_heure=timezone.now(),
                    anomalie=True, prediction_modele=True, score=-0.1, indices=['Test'], niveau_risque='eleve')
                data = self.client.post(self.simulation, self.payload).json()
                analyse.assert_called_once_with('agent_demo_001', 'inhabituelle')
            identifiant = data['notification']['id']
            self.assertIsNone(autre.get(self.compteur+'?source=demo').json()['demo'])
            self.assertEqual(autre.post(self.action, {'action':'reset', 'id':identifiant}).status_code, 404)
            self.assertEqual(self.client.post(self.simulation, self.payload).status_code, 409)
            self.assertFalse(self.client.get(self.compteur+'?source=demo').json()['demo']['lue'])
            def agir(choix):
                return self.client.post(self.action, {'action':choix, 'id':identifiant}).json()['demo']
            self.assertTrue(agir('lire')['lue'])
            self.assertIsNone(agir(action))
            self.assertEqual(self.client.session['ia_derniere_decision']['statut'], statut)
            self.assertIsNone(self.client.get(self.compteur+'?source=demo').json()['demo'])
            self.assertEqual(self.client.get(self.compteur).json(), {'alertes_non_lues':1})
        alerte.refresh_from_db()
        self.assertFalse(alerte.lue)
        self.assertEqual(alerte.statut, 'a_traiter')
        self.assertEqual(AlerteConnexion.objects.count(), 1)
        self.assertEqual(list(JournalConnexion.objects.values()), avant)

    def test_sans_anomalie_et_scenarios_simples(self):
        with patch('utilisateurs.views.executer_simulation') as analyse:
            for scenario in ('habituelle', 'inhabituelle'):
                analyse.return_value = dict(date_heure=timezone.now(), anomalie=False,
                    prediction_modele=True, indices=[], niveau_risque='modere')
                payload = dict(self.payload, scenario=scenario)
                self.assertIsNone(self.client.post(self.simulation, payload).json()['notification'])
                self.assertIsNone(self.client.get(self.compteur+'?source=demo').json()['demo'])

    def test_permissions_et_seuils(self):
        self.assertEqual(self.client.get(self.action).status_code, 405)
        with self.settings(AI_DEMO_MODE=False):
            self.assertEqual(self.client.post(self.simulation, self.payload).status_code, 404)
            self.assertEqual(self.client.get(self.etat+'?source=demo').status_code, 404)
        with patch('utilisateurs.views.charger_modele', return_value={}):
            data = self.client.get(self.etat).json()
            self.assertEqual((data['total'], data['analyses'], data['manque_tentatives']), (1,0,29))
            debut = JournalConnexion.objects.get().date_heure
            JournalConnexion.objects.bulk_create([JournalConnexion(succes=True, score_anomalie=0,
                date_heure=debut-timedelta(hours=215)) for _ in range(29)])
            data = self.client.get(self.etat).json()
            self.assertEqual((data['analyses'], data['manque_tentatives']), (29,0))
        self.admin.is_staff = False
        self.admin.save()
        for url in (self.compteur, self.etat, self.action, self.simulation):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_tableau_filtres_decision_unique(self):
        url = reverse('utilisateurs:ia_dashboard')
        now = timezone.now().astimezone(TUNIS)
        for jour in [0, 1, 2, 3, 4, 5, 10, 35, -2]:
            entree = JournalConnexion.objects.create(date_heure=now-timedelta(days=jour), succes=False,
                                                      score_anomalie=-.25, utilisateur=self.admin)
            alerte = AlerteConnexion.objects.create(connexion=entree)
        for filtre, nombre in [('1',1), ('7',6), ('30',7), ('tout',8)]:
            r = self.client.get(url, {'source':'reel','periode':filtre})
            self.assertEqual(r.context['nombre'], nombre)
            self.assertEqual(r.context['nombre_anomalies'], nombre)
            self.assertEqual(len(r.context['page']), min(5,nombre))
            self.assertNotContains(r, 'RandomForest')
            self.assertNotContains(r, 'id="essai"')
        self.assertEqual(len(self.client.get(url, {'page':2}).context['page']), 3)
        cible = reverse('utilisateurs:traiter_alerte', args=[AlerteConnexion.objects.order_by('pk').first().pk])
        self.assertEqual(self.client.post(cible, {'statut':'confirmee'}).status_code, 302)
        self.assertEqual(self.client.post(cible, {'statut':'fausse_alerte'}).status_code, 409)
        self.assertEqual(self.client.get(url).context['alertes_non_traitees'], 7)

    def test_mode_et_reset(self):
        url = reverse('utilisateurs:ia_dashboard')
        with patch('utilisateurs.views.charger_modele', return_value={'modele':object()}) as charger, patch(
                'utilisateurs.views.charger_evenements_demo', return_value=[]):
            self.client.get(url, {'source':'demo'})
            self.assertTrue(self.client.get(url).context['mode_demo'])
            self.assertTrue(all(c.args == ('anomalie','demo') for c in charger.call_args_list))
        self.assertEqual(self.client.post(self.action, {'action':'reinitialiser'}).status_code, 200)
        self.assertNotIn('ia_essais', self.client.session)

    def test_signal_modele_disponible_historique_insuffisant(self):
        from utilisateurs.signals import _enregistrer_tentative
        from utilisateurs.services.ia import ModeleIAIndisponible
        modele = Mock()
        modele.predict.return_value = [-1]
        modele.decision_function.return_value = [-0.2]
        with patch('utilisateurs.signals.charger_modele',
                   side_effect=[ModeleIAIndisponible(), {'modele':modele}]):
            entree = _enregistrer_tentative(self.admin, True, None)
        self.assertEqual(entree.score_anomalie, -.2)
        self.assertEqual(entree.source_modele, 'demo')
        self.assertFalse(entree.anomalie_detectee)
        self.assertFalse(AlerteConnexion.objects.exists())

    def test_cache_navigation_et_periode_synthetique(self):
        modele = Mock()
        modele.predict.return_value = [1]
        futur = timezone.now() + timedelta(days=20)
        lignes = [dict(profil_id='agent_demo_003', date_heure=futur, succes=True,
                       ip_pseudonym='test', navigateur='Firefox', echecs_recents=0)]
        with patch('utilisateurs.views.charger_modele', return_value={'modele': modele}), patch(
                'utilisateurs.views.charger_evenements_demo', return_value=lignes):
            for periode in ('tout','7','30'):
                response = self.client.get(reverse('utilisateurs:ia_dashboard'), {'source':'demo','periode':periode})
                self.assertEqual(response.context['nombre'], 1)
                self.assertLessEqual(response.context['derniere'], timezone.now())
            modele.predict.assert_called_once()
        self.assertEqual(lignes[0]['date_heure'], futur)
