import joblib
from django.core.management.base import BaseCommand
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from DocumentsApp.donnees_entrainement import generer
from DocumentsApp.ia_classification import FICHIER, nettoyer
from DocumentsApp.models import document


def nouveau_tfidf():
    # n-grammes de caractères : "construire" et "construction" se ressemblent
    return TfidfVectorizer(preprocessor=nettoyer, analyzer='char_wb',
                           ngram_range=(3, 5), sublinear_tf=True)


class Command(BaseCommand):
    help = "Entraîne le modèle IA qui classe automatiquement la catégorie d'un document."

    def handle(self, *args, **kwargs):
        # 1) Données : exemples générés + vrais documents de la base
        X, y = generer(n_par_categorie=40)
        reels = list(document.objects.values_list('nom_doc', 'description', 'categorie'))
        X += [f"{nom} {description}" for nom, description, _ in reels]
        y += [categorie for _, _, categorie in reels]
        self.stdout.write(f"Exemples : {len(X)} (dont {len(reels)} documents réels)")

        # 2) Apprentissage 75 % / test 25 %
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

        # 3) Comparaison de 3 modèles
        candidats = {
            'Naive Bayes': MultinomialNB(alpha=0.1),
            'Régression logistique': LogisticRegression(max_iter=2000, C=10),
            'SVM linéaire': LinearSVC(C=1),
        }
        self.stdout.write("\nComparaison des modèles (précision sur le test) :")
        for nom, classifieur in candidats.items():
            pipeline = make_pipeline(nouveau_tfidf(), classifieur).fit(Xtr, ytr)
            self.stdout.write(f"  - {nom:24} {accuracy_score(yte, pipeline.predict(Xte)):.0%}")

        # 4) Modèle retenu : régression logistique (donne une probabilité = % de confiance)
        retenu = make_pipeline(nouveau_tfidf(), LogisticRegression(max_iter=2000, C=10)).fit(Xtr, ytr)
        predictions = retenu.predict(Xte)
        self.stdout.write("\nRapport détaillé (régression logistique) :")
        self.stdout.write(classification_report(yte, predictions, zero_division=0))
        self.stdout.write("Matrice de confusion (lignes = vraie catégorie, colonnes = prédite) :")
        self.stdout.write(f"  Ordre : {[str(c) for c in retenu.classes_]}")
        self.stdout.write(str(confusion_matrix(yte, predictions, labels=retenu.classes_)))

        # 5) Réentraînement sur toutes les données puis sauvegarde
        retenu.fit(X, y)
        joblib.dump(retenu, FICHIER)
        self.stdout.write(self.style.SUCCESS(f"\nModèle enregistré dans {FICHIER}"))