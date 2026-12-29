"""Jeu de données d'entraînement : phrases d'exemple pour chaque catégorie de document."""
import random

# Pour chaque catégorie : des sujets typiques
SUJETS = {
    'Etat civil': [
        "acte de naissance", "extrait d'acte de naissance", "acte de mariage", "certificat de décès",
        "livret de famille", "certificat de résidence", "légalisation de signature", "copie conforme",
        "changement de nom", "fiche d'état civil", "certificat de vie", "déclaration de naissance",
        "publication des bans de mariage", "certificat de nationalité", "acte de divorce",
    ],
    'Urbanisme': [
        "permis de construire", "permis de bâtir une maison", "autorisation de travaux", "plan d'aménagement urbain",
        "certificat d'urbanisme", "ouverture de chantier", "extension d'un bâtiment", "démolition d'un immeuble",
        "lotissement de terrain", "plan de construction", "conformité des travaux", "rénovation de façade",
        "alignement de voirie", "permis de démolir", "zone constructible",
    ],
    'Environnement': [
        "collecte des déchets", "ramassage des ordures ménagères", "nettoyage des espaces verts", "campagne de propreté",
        "entretien des jardins publics", "plantation d'arbres", "pollution de l'eau", "recyclage des déchets",
        "dépôt sauvage d'ordures", "traitement des eaux usées", "lutte contre les moustiques", "nuisances olfactives",
        "désinfection des quartiers", "gestion des bacs à ordures", "nettoyage de la plage",
    ],
    'Fiscalite': [
        "taxe d'habitation", "taxe sur les immeubles bâtis", "impôt local", "redevance municipale",
        "taxe sur les terrains non bâtis", "paiement des taxes municipales", "exonération fiscale", "recouvrement des impôts",
        "taxe sur les enseignes publicitaires", "droit de stationnement", "patente commerciale", "avis d'imposition",
        "pénalité de retard fiscal", "taxe hôtelière", "redevance d'occupation du domaine public",
    ],
    'RH': [
        "recrutement d'agents municipaux", "demande de congé annuel", "contrat de travail d'un employé", "fiche de paie du personnel",
        "promotion d'un fonctionnaire", "formation des agents", "évaluation annuelle du personnel", "demande de mutation",
        "départ à la retraite", "absence pour maladie", "planning des équipes", "concours de recrutement",
        "dossier administratif d'un employé", "heures supplémentaires", "attestation de travail",
    ],
    'Finances': [
        "facture d'électricité", "facture d'eau", "budget annuel de la commune", "paiement d'un fournisseur",
        "bon de commande", "bilan comptable", "dépenses de fonctionnement", "rapport financier",
        "subvention de l'État", "marché public de fournitures", "relevé bancaire", "devis de travaux",
        "situation de trésorerie", "comptabilité de la mairie", "achat de matériel",
    ],
    'Services administratifs': [
        "éclairage public en panne", "demande de rendez-vous", "attestation administrative", "horaires d'ouverture des services",
        "note de service interne", "réclamation d'un citoyen sur un service", "organisation du guichet unique", "demande d'information",
        "courrier du maire", "procès-verbal de réunion", "inscription sur un registre", "carte de stationnement",
        "accueil des citoyens", "réservation d'une salle municipale", "demande de badge d'accès",
    ],
    'Affaires juridiques': [
        "litige avec un prestataire", "contentieux devant le tribunal", "contrat de location d'un local", "convention de partenariat",
        "avis juridique", "plainte contre la commune", "mise en demeure", "arrêté municipal",
        "délibération du conseil municipal", "procédure d'expropriation", "nuisances sonores et voisinage", "assurance responsabilité civile",
        "recours administratif", "contrat de concession", "règlement intérieur",
    ],
}

DEBUTS = [
    "Demande de", "Dossier concernant", "Document relatif à", "Rapport sur", "Courrier au sujet de",
    "Suivi de", "Note concernant", "Traitement de", "Déclaration de", "Notification de",
]
FINS = [
    "", "", "pour le quartier Nord", "au centre-ville", "pour l'année 2026", "déposé par un citoyen",
    "transmis au service concerné", "à traiter rapidement", "de la municipalité", "en cours de vérification",
]


def generer(n_par_categorie=40, graine=42):
    """Retourne deux listes : textes et catégories."""
    random.seed(graine)
    textes, categories = [], []
    for categorie, sujets in SUJETS.items():
        for _ in range(n_par_categorie):
            texte = f"{random.choice(DEBUTS)} {random.choice(sujets)} {random.choice(FINS)}".strip()
            textes.append(texte)
            categories.append(categorie)
    return textes, categories