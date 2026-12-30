from collections import Counter, defaultdict, deque
from datetime import timedelta
from threading import Lock

from django.utils import timezone

from .calendrier import TUNIS, horaire_habituel
from .demo import anomalies_predit, profils_demo


def activite(bundle, evenements, demo):
    # Fonction en réserve, hors du parcours de sécurité.
    from .forecast import construire_series_horaires, prevoir_sept_jours, resumer_activite

    dates, valeurs = construire_series_horaires(evenements)
    if not dates or len(valeurs) < 168:
        return {}
    maintenant = timezone.now().astimezone(TUNIS).replace(minute=0, second=0, microsecond=0)
    if demo:
        # Décalage par semaines entières, sans modifier les observations du CSV.
        semaines = (maintenant.date() - dates[-1].date()).days // 7
        dates[-1] += timedelta(weeks=semaines)
        if dates[-1] > maintenant:
            dates[-1] -= timedelta(weeks=1)
    else:
        manque = int((maintenant - dates[-1]).total_seconds() // 3600)
        if manque > 0:
            dates.append(maintenant)
            valeurs.extend([0] * manque)
    semaine = prevoir_sept_jours(bundle, dates, valeurs, jours_complets=True, reference=maintenant)
    brut = sum(h['connexions'] for h in semaine[:24])
    # La fermeture intervient uniquement apres la prediction recursive.
    semaine = [
        h if horaire_habituel(h['date_heure']) else dict(h, connexions=0)
        for h in semaine
    ]
    jours = [semaine[i:i + 24] for i in range(0, 168, 24)]
    totaux = [round(sum(h['connexions'] for h in jour)) for jour in jours]
    heures = [round(h['connexions']) for h in jours[0]]
    duree = 4
    resume = resumer_activite(semaine, duree)
    seuil = resume['seuil_forte']
    minimum = min(h["connexions"] for h in semaine if horaire_habituel(h["date_heure"]))
    pic = None
    for i in range(len(semaine)):
        valeur = semaine[i]['connexions']
        avant = semaine[i - 1]['connexions'] if i else 0
        apres = semaine[i + 1]['connexions'] if i + 1 < len(semaine) else 0
        if valeur > avant and valeur >= apres and valeur >= seuil and valeur > minimum:
            pic = semaine[i]['date_heure']
            break
    debut = resume['maintenance']['date_heure']
    return {
        'fermeture': semaine[0]['date_heure'].weekday() == 6,
        'total_modele': round(brut, 2),
        'demain': semaine[0]['date_heure'], 'total': totaux[0],
        'pic': pic, 'fin_pic': pic + timedelta(hours=1) if pic else None,
        'debut': debut, 'fin': debut + timedelta(hours=duree),
        'chart': {'heures': heures, 'jours': totaux,
                  'dates': [jour[0]['date_heure'].date().isoformat() for jour in jours]},
    }


def incidents(evenements, lignes, demo):
    historiques = defaultdict(lambda: deque(maxlen=None if demo else 500))
    par_cle = defaultdict(list)
    for ligne in lignes:
        profil = ligne['identifiant'] if demo else ligne['profil_id']
        par_cle[profil, ligne['date_heure']].append(ligne)
    for e in sorted(evenements, key=lambda e: e['date_heure']):
        historique = historiques[e['profil_id']]
        for ligne in par_cle.pop((e['profil_id'], e['date_heure']), []):
            heures = Counter(h['date_heure'].astimezone(TUNIS).hour for h in historique if h['succes'] and h['date_heure'] < e['date_heure'])
            ligne['succes'] = e['succes']
            for cle, champ in [('ip_etat', 'ip_pseudonym'), ('nav_etat', 'navigateur')]:
                valeur = e.get(champ)
                ligne[cle] = ('Non renseigné' if not valeur else
                              'Connu' if any(h.get(champ) == valeur for h in historique
                                             if h['date_heure'] < e['date_heure']) else 'Inconnu')
            if sum(heures.values()) >= 3:
                ligne['habitude'] = f'{heures.most_common(1)[0][0]:02d} h'
        historique.append(e)

    groupes = []
    derniers = {}
    for ligne in sorted(lignes, key=lambda a: a['date_heure'], reverse=True):
        indices = ' '.join(ligne['indices']).lower()
        ligne['motif'] = (
            'Échecs répétés' if ligne['echecs'] >= 3 else
            'Horaire inhabituel' if 'horaire' in indices else
            'Nouveau navigateur' if 'navigateur' in indices else
            'Nouvelle adresse IP' if 'adresse ip' in indices else 'Connexion inhabituelle'
        )
        ligne['nouveau'] = 'navigateur' in indices
        ligne['nouvelle'] = 'adresse ip' in indices
        cle = (ligne.get('profil_id', ligne['identifiant']), ligne['ip'], ligne['navigateur'])
        groupe = derniers.get(cle)
        if not groupe or groupe['date_heure'] - ligne['date_heure'] > timedelta(minutes=10):
            groupe = derniers[cle] = dict(ligne, tentatives=[])
            groupes.append(groupe)
        groupe['tentatives'].append(ligne)
        if ligne['niveau_risque'] == 'eleve':
            groupe.update(niveau_risque='eleve', motif=ligne['motif'])
    return groupes


class _DernierCalcul:
    """Une seule version par calcul, y compris en cas de requêtes simultanées."""

    def __init__(self):
        self.verrou = Lock()
        self.version = None

    def obtenir(self, version, calcul):
        with self.verrou:
            if self.version != version:
                self.valeur = calcul()
                self.version = version
            return self.valeur


_previsions = {True: _DernierCalcul(), False: _DernierCalcul()}
_securite_demo = _DernierCalcul()


def prevision_dashboard(bundle, evenements, demo):
    # Le chargeur remplace le modèle en mémoire à chaque nouvelle version.
    # En réel seules la date et la réussite alimentent la série horaire.
    donnees = evenements if demo else tuple(
        (e['date_heure'], e['succes']) for e in evenements
    )
    periode = timezone.now().astimezone(TUNIS).replace(minute=0, second=0, microsecond=0)
    version = (bundle['modele'], periode, id(evenements) if demo else None, donnees)
    return _previsions[demo].obtenir(version, lambda: activite(bundle, evenements, demo))


def securite_demo(bundle, evenements):
    def calcul():
        anomalies = anomalies_predit(evenements, bundle)
        groupes = incidents(evenements, anomalies, True) if anomalies else []
        dates = [e['date_heure'] for e in evenements]
        return {
            'dates': dates,
            'nombre': len(dates),
            'premiere': min(dates, default=None),
            'derniere': max(dates, default=None),
            'nombre_anomalies': len(anomalies),
            'groupes': groupes,
            'profils_demo': profils_demo(evenements),
        }

    version = (bundle['modele'], timezone.localdate(timezone=TUNIS), id(evenements), evenements)
    return _securite_demo.obtenir(version, calcul)
