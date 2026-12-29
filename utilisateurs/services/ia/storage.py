from functools import lru_cache
import pickle
from tempfile import NamedTemporaryFile
from pathlib import Path

import joblib
from django.conf import settings

from . import ModeleIAIndisponible


def repertoire_modeles():
    return Path(settings.BASE_DIR) / 'utilisateurs' / '.modeles_ia'


def chemin_dataset_demo():
    return Path(settings.BASE_DIR) / 'utilisateurs' / 'donnees_locales' / 'connexions_demo.csv'


def chemin_modele(famille, source):
    return repertoire_modeles() / f'{source}_{famille}.joblib'


def enregistrer_modele(famille, source, bundle):
    repertoire = repertoire_modeles()
    repertoire.mkdir(parents=True, exist_ok=True)
    # La navigation continue de lire le modèle précédent pendant la sauvegarde.
    with NamedTemporaryFile(dir=repertoire, suffix='.tmp', delete=False) as fichier:
        temporaire = Path(fichier.name)
    try:
        joblib.dump(bundle, temporaire)
        temporaire.replace(chemin_modele(famille, source))
    finally:
        temporaire.unlink(missing_ok=True)


@lru_cache(maxsize=8)
def _charger_modele_cache(chemin, modification_ns, taille, identifiant):
    try:
        return joblib.load(chemin)
    except (
        OSError,
        EOFError,
        KeyError,
        IndexError,
        RuntimeError,
        ImportError,
        ValueError,
        TypeError,
        AttributeError,
        pickle.UnpicklingError,
    ) as exc:
        raise ModeleIAIndisponible(
            f'Impossible de charger le modèle {chemin.name}.'
        ) from exc


def charger_modele(famille, source):
    chemin = chemin_modele(famille, source)
    try:
        informations = chemin.stat()
    except OSError as exc:
        raise ModeleIAIndisponible(
            f'Modèle {famille} ({source}) absent : {chemin}'
        ) from exc
    if not chemin.is_file():
        raise ModeleIAIndisponible(
            f'Modèle {famille} ({source}) absent : {chemin}'
        )
    bundle = _charger_modele_cache(
        str(chemin),
        informations.st_mtime_ns,
        informations.st_size,
        informations.st_ino,
    )
    if famille == 'anomalie':
        from sklearn.ensemble import IsolationForest
        model = bundle.get('modele') if isinstance(bundle, dict) else None
        if (not isinstance(model, IsolationForest)
                or getattr(model, 'n_features_in_', None) not in ((6, 7) if source == 'reel' else (7,))
                or not hasattr(model, 'offset_') or bundle.get('source', source) != source):
            raise ModeleIAIndisponible('Modèle de sécurité incompatible.')
    return bundle
