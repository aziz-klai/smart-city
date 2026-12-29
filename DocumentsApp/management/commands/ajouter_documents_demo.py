from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from DocumentsApp.models import document

# (nom, description, type_doc, categorie, statut)
DOCS = [
    ("Permis de construire villa", "Demande de permis de construire pour une villa au quartier Nord", "Autorisation", "Urbanisme", "Valide"),
    ("Autorisation de chantier", "Autorisation d'ouverture d'un chantier de construction route principale", "Autorisation", "Urbanisme", "En_cours"),
    ("Rapport travaux école", "Rapport de suivi des travaux de construction de l'école primaire", "Correspondance", "Urbanisme", "Valide"),
    ("Plan d'urbanisme 2027", "Plan d'aménagement urbain et zones constructibles", "Decision municipale", "Urbanisme", "Valide"),
    ("Facture électricité", "Facture d'électricité de l'hôtel de ville", "Facture", "Finances", "Valide"),
    ("Facture eau bibliothèque", "Paiement de la facture d'eau de la bibliothèque municipale", "Facture", "Finances", "Archive"),
    ("Taxe habitation 2026", "Avis de taxe d'habitation et redevances municipales", "Decision municipale", "Fiscalite", "En_cours"),
    ("Réclamation éclairage", "Plainte d'un citoyen concernant l'éclairage public en panne", "Reclamation", "Services administratifs", "En_cours"),
    ("Réclamation bruit", "Signalement de nuisances sonores près du marché", "Reclamation", "Affaires juridiques", "Refuse"),
    ("Collecte des déchets", "Planning de collecte des ordures ménagères par quartier", "Decision municipale", "Environnement", "Valide"),
    ("Campagne propreté", "Organisation d'une campagne de nettoyage des espaces verts", "Correspondance", "Environnement", "En_cours"),
    ("Contrat entretien", "Contrat d'entretien des bâtiments municipaux avec un prestataire", "Contrat", "Affaires juridiques", "Valide"),
    ("Recrutement agents", "Demande de recrutement de nouveaux agents municipaux", "Demande administrative", "RH", "En_cours"),
    ("Congés du personnel", "Planning des congés annuels du personnel", "Correspondance", "RH", "Archive"),
    ("Acte de naissance", "Demande d'extrait d'acte de naissance", "Demande administrative", "Etat civil", "Valide"),
]


class Command(BaseCommand):
    help = "Ajoute 15 documents de démonstration pour la recherche intelligente."

    def handle(self, *args, **kwargs):
        aujourdhui = timezone.localdate()
        crees = 0
        for i, (nom, description, type_doc, categorie, statut) in enumerate(DOCS):
            _, cree = document.objects.get_or_create(
                nom_doc=nom,
                defaults={
                    'description': description,
                    'type_doc': type_doc,
                    'categorie': categorie,
                    'statut': statut,
                    'date': aujourdhui + timedelta(days=i * 3),
                },
            )
            crees += cree
        self.stdout.write(self.style.SUCCESS(
            f"{crees} documents ajoutés ({len(DOCS) - crees} existaient déjà)."))