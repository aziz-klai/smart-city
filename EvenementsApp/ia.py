from pathlib import Path
import joblib
from django.db.models import Avg, F, FloatField, ExpressionWrapper
from .models import Evenement

FICHIER = Path(__file__).parent / 'modele_participants.joblib'
TYPES = ['cul', 's', 'conf', 'r', 'f', 'a']

def taux_historique(type_):
    """Taux de remplissage moyen des événements terminés du même type."""
    qs = Evenement.objects.filter(type=type_, statut='t', nb_participants__isnull=False, capacite__gt=0)
    taux = qs.aggregate(t=Avg(ExpressionWrapper(F('nb_participants') * 1.0 / F('capacite'),
                                                output_field=FloatField())))['t']
    return taux if taux is not None else 0.6

def variables(type_, dt, lieu, capacite, lieux, taux=None):
    taux = taux_historique(type_) if taux is None else taux
    return [TYPES.index(type_), dt.month, dt.weekday(), dt.hour,
            lieux.index(lieu) if lieu in lieux else len(lieux), capacite, taux * capacite]

def predire_participants(ev):
    paquet = joblib.load(FICHIER)
    x = variables(ev.type, ev.date_heure, ev.lieu, ev.capacite, paquet['lieux'])
    return min(ev.capacite, round(paquet['modele'].predict([x])[0]))

def predire_depuis_valeurs(type_, dt, lieu, capacite):
    if not FICHIER.exists():
        return None
    paquet = joblib.load(FICHIER)
    x = variables(type_, dt, lieu, capacite, paquet['lieux'])
    return max(0, min(capacite, round(paquet['modele'].predict([x])[0])))