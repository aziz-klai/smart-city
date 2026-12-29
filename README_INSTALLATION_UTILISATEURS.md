# Smart City – installation du module Utilisateurs

## 1. Récupérer le projet

Sous Windows, installer Git et Python 3.12 64 bits avec pip et venv. Prévoir Internet pour pip. Ouvrir PowerShell à la racine du projet, dans un dossier privé hors synchronisation. Après intégration dans main, sur un dépôt propre déjà positionné sur main, exécuter

~~~powershell
git status -sb
git pull --ff-only origin main
~~~

Avant toute mise à jour, arrêter Django et sauvegarder la base et le fichier .env hors du dépôt. Si Git suit encore db.sqlite3, une mise à jour qui retire cette base de Git peut supprimer la copie locale. En cas de modifications locales, conserver son travail et vérifier avec le groupe avant de poursuivre. Pour une installation vierge, préférer un nouveau clone après retrait de la base du suivi. Ne pas réutiliser de base personnelle partagée.

## 2. Installer

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\installer_module_utilisateurs.ps1
~~~

Lire le script avant exécution. Cette commande limite la dérogation à cette session. Utiliser Python 3.10 minimum, de préférence 3.12. Le script crée .venv si absent, installe et vérifie les dépendances, complète .env et affiche le plan de toutes les applications. Sur une base existante avec migrations en attente, saisir OUI uniquement après sauvegarde. Tout autre choix interrompt l’installation avant migration. Relancer le script pour reprendre. Un .venv incomplet est conservé et signalé.

Le script génère les clés locales OTP_SECRET et DJANGO_SECRET_KEY manquantes. Conserver les clés existantes. Les variables système ont priorité sur .env, y compris si elles sont vides. Utiliser un fichier UTF-8, une ligne NOM=valeur sans guillemets. En cas de changement de clé Django, se reconnecter. Sans clé Django configurée, une clé temporaire change à chaque redémarrage. Ne jamais partager .env, les fichiers OAuth, la base, les journaux ou les modèles locaux.

Le CSV synthétique et le modèle IsolationForest de démonstration sont créés seulement si absents. Charger uniquement des modèles de confiance. Si le modèle local est incompatible, le sauvegarder hors du projet puis lancer explicitement la commande suivante pour le remplacer depuis le CSV local

~~~powershell
.\.venv\Scripts\python.exe manage.py entrainer_modeles_ia --source demo
~~~

## 3. Vérifier et démarrer

~~~powershell
$python = '.\.venv\Scripts\python.exe'
& $python manage.py showmigrations utilisateurs
& $python manage.py test utilisateurs --settings=config.test_recuperation --noinput
~~~

Les trois migrations Utilisateurs doivent être cochées. Les tests utilisent une base en mémoire et des courriels simulés. Sur une base vierge, créer le premier administrateur une seule fois

~~~powershell
& $python manage.py createsuperuser
~~~

Démarrer ensuite le serveur local

~~~powershell
& $python manage.py runserver 127.0.0.1:8000
~~~

Ouvrir http://127.0.0.1:8000/ et se connecter avec son adresse électronique. Vérifier la liste, les filtres, les statistiques, la cloche et le tableau de sécurité avec un administrateur. Le mode démo est actif par défaut en développement. Pour le désactiver, définir $env:SMARTCITY_AI_DEMO_MODE='false' dans PowerShell avant le démarrage. DEBUG est actif, réserver cette configuration au développement local.

## 4. Activer les courriels sur chaque PC

Gmail est facultatif pour démarrer. Les codes OTP et les notifications après réinitialisation nécessitent un expéditeur opérationnel. Sans celui-ci, la réponse publique reste générique et le diagnostic apparaît dans les journaux du serveur.

1. Activer Gmail API dans Google Cloud, configurer le consentement OAuth, ajouter son compte comme utilisateur de test si nécessaire et créer un client Application de bureau.
2. Créer un dossier privé SmartCitySecrets dans son dossier utilisateur Windows. Y placer le fichier téléchargé sous le nom credentials.json. Ne jamais utiliser le compte personnel d’un autre membre.
3. Dans .env, définir EMAIL_MODE=gmail et laisser EMAIL_HOST_USER et DEFAULT_FROM_EMAIL vides pour le compte autorisé. Les chemins personnalisés GMAIL_CREDENTIALS_PATH et GMAIL_TOKEN_PATH sont facultatifs et doivent désigner deux fichiers distincts hors du dépôt.
4. Arrêter Django, exécuter la commande ci-dessous et autoriser uniquement l’envoi Gmail dans le navigateur. Vérifier la confirmation dans le terminal. Le jeton token.json reste dans SmartCitySecrets.

~~~powershell
.\.venv\Scripts\python.exe manage.py autoriser_gmail
~~~

Redémarrer Django. Relancer la commande si le consentement expire ou est révoqué. Pour SMTP, consulter README_RECUPERATION_MDP.md. Ne tester un envoi réel qu’avec un compte destinataire autorisé.

## 5. Réentraînement facultatif

Aucune tâche Windows n’est créée par l’installation. Pour contrôler le seuil sans entraîner ni enregistrer de modèle réel, exécuter

~~~powershell
.\.venv\Scripts\python.exe manage.py entrainer_modeles_ia --source reel --dry-run
~~~

Consulter README_SMART_SECURITY.md pour le fonctionnement de la tâche et les scripts séparés installer_planification.ps1 et desinstaller_planification.ps1. Conserver le contrôle manuel de la planification.
