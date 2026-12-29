import re, unicodedata
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .models import document

SYNONYMES = {
    'construction': ['construction', 'construire', 'permis', 'batir', 'urbanisme', 'chantier', 'autorisation'],
    'permis': ['permis', 'autorisation', 'construction', 'urbanisme'],
    'autorisation': ['autorisation', 'permis', 'licence', 'accord'],
    'facture': ['facture', 'paiement', 'finances', 'comptabilite'],
    'taxe': ['taxe', 'impot', 'fiscalite', 'redevance'],
    'dechet': ['dechet', 'proprete', 'environnement', 'ordures'],
    'plainte': ['plainte', 'reclamation', 'signalement'],
}
MOTS_VIDES = {'je', 'cherche', 'les', 'des', 'de', 'du', 'la', 'le', 'un', 'une', 'document',
              'documents', 'concernant', 'sur', 'pour', 'et', 'a', 'au', 'aux', 'en', 'dans'}

def normaliser(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    return re.sub(r'[^a-z0-9 ]', ' ', ''.join(c for c in t if unicodedata.category(c) != 'Mn'))

def racine(m):
    for s in ('ations', 'ation', 'ements', 'ement', 'ments', 'ment', 'ions', 'ion', 'ees', 'es', 'ee', 'e', 's'):
        if len(m) > len(s) + 3 and m.endswith(s):
            return m[:-len(s)]
    return m

def etendre(requete):
    mots = [m for m in normaliser(requete).split() if m not in MOTS_VIDES]
    termes = list(mots)
    for m in mots:
        for cle, syn in SYNONYMES.items():
            if racine(m) == racine(cle) or m in syn:
                termes += syn
    return ' '.join(racine(t) for t in ' '.join(termes).split())

def recherche_intelligente(requete, seuil=0.05):
    docs = list(document.objects.all())
    if not docs or not requete.strip():
        return []
    textes = [' '.join(racine(m) for m in normaliser(
        f"{d.nom_doc} {d.description} {d.get_type_doc_display()} {d.get_categorie_display()}").split())
        for d in docs]
    X = TfidfVectorizer().fit_transform(textes + [etendre(requete)])
    scores = cosine_similarity(X[-1], X[:-1]).ravel()
    return sorted([(d, round(s * 100)) for d, s in zip(docs, scores) if s >= seuil], key=lambda r: -r[1])