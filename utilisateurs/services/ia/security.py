from datetime import datetime, timedelta

from .calendrier import TUNIS


def nom_profil(profil):
    return 'Agent ' + profil.removeprefix('agent_demo_') if profil.startswith('agent_demo_') else profil


def bilan(dates, groupes, maintenant, periode, demo, simulations):
    # Décaler uniquement la présentation, jamais les objets du cache ou le CSV.
    decalage = timedelta()
    if demo and dates:
        decalage = timedelta(weeks=(maintenant - max(dates)).days // 7)
    debut = None
    if periode != 'tout':
        debut = maintenant.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=int(periode)-1)

    def visible(date):
        return (not debut or date >= debut) and date <= maintenant

    analyses = [d + decalage for d in dates if visible(d + decalage)]
    resultat = []
    attente = 0
    for groupe in groupes:
        lignes = []
        for t in groupe['tentatives']:
            date = t['date_heure'] + decalage
            if visible(date):
                lignes.append(dict(t, date_heure=date, nom=nom_profil(t['identifiant']) if demo else t['identifiant']))
        if not lignes:
            continue
        attente += sum(t['statut'] == 'À traiter' for t in lignes)
        principal = max(lignes, key=lambda t: {'faible': 0, 'modere': 1, 'eleve': 2}[t['niveau_risque']])
        statuts = {t['statut'] for t in lignes}
        statut = 'À traiter' if 'À traiter' in statuts else (lignes[0]['statut'] if len(statuts)==1 else 'Décisions multiples')
        resultat.append(dict(principal, date_heure=lignes[0]['date_heure'], statut=statut, tentatives=lignes))

    for simulation in simulations:
        date = datetime.fromisoformat(simulation['instant'])
        if not visible(date):
            continue
        analyses.append(date)
        if not simulation.get('id'):
            continue
        attente += int(simulation['statut'] == 'À traiter')
        ligne = dict(simulation, date_heure=date, nom=nom_profil(simulation['profil']),
                     motif='Horaire inhabituel' if simulation['echecs'] else 'Connexion inhabituelle',
                     niveau_risque=simulation['niveau'])
        resultat.append(dict(ligne, tentatives=[ligne]))
    resultat.sort(key=lambda g: g['date_heure'], reverse=True)
    return dict(groupes=resultat, nombre=len(analyses), nombre_anomalies=len(resultat),
                alertes_non_traitees=attente, premiere=debut or min(analyses, default=None),
                derniere=maintenant if debut else max(analyses, default=None))
