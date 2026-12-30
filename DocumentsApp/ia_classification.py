"""IA du module Documents : classification automatique de la catégorie."""
import re
import unicodedata
from pathlib import Path

import joblib

FICHIER = Path(__file__).parent / 'modele_classification.joblib'
SEUIL_CONFIANCE = 40  # en dessous, la suggestion est jugée incertaine


def nettoyer(texte):
    """Minuscules, sans accents, sans ponctuation (utilisé par le TF-IDF)."""
    texte = unicodedata.normalize('NFD', (texte or '').lower())
    texte = ''.join(c for c in texte if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9 ]', ' ', texte)


def suggerer_categorie(texte):
    """
    Retourne un dictionnaire avec la catégorie proposée, sa confiance (%)
    et les 3 catégories les plus probables. Retourne None si le modèle
    n'est pas entraîné ou si le texte est vide.
    """
    if not FICHIER.exists() or not (texte or '').strip():
        return None
    modele = joblib.load(FICHIER)
    probas = modele.predict_proba([texte])[0]
    classement = sorted(zip(modele.classes_, probas), key=lambda c: -c[1])
    code, proba = classement[0]
    return {
        'categorie': str(code),
        'confiance': int(round(proba * 100)),
        'incertain': bool(proba * 100 < SEUIL_CONFIANCE),
        'top3': [[str(c), int(round(p * 100))] for c, p in classement[:3]],
    }