# Smart City — Récupération du mot de passe

## Vérification isolée

Depuis la racine du projet, utiliser PowerShell. Sur un nouveau PC, installer Python compatible avec Django 5.2 et les dépendances du projet. Ne pas transférer .venv, .env, la base personnelle ni les secrets. Conserver le code Smart Security AI, ses services, les migrations utilisateurs 0001, 0002 et 0003 et les ressources statiques. Si une autre migration dépend déjà de 0002, résoudre le conflit de migrations avant toute application.

~~~powershell
if (!(Test-Path .\.venv\Scripts\python.exe)) { py -3 -m venv .venv }
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python manage.py check --settings=config.test_recuperation
& $python manage.py makemigrations utilisateurs --check --dry-run --settings=config.test_recuperation
& $python manage.py test utilisateurs --settings=config.test_recuperation --noinput
~~~

Ces commandes Django utilisent SQLite en mémoire. Les tests utilisent une boîte d’envoi en mémoire. Lancer les commandes une par une et corriger toute erreur avant de continuer.

## Gmail API avec OAuth 2.0

1. Activer Gmail API dans Google Cloud, configurer le consentement et ajouter le compte expéditeur aux utilisateurs de test si nécessaire. Créer un client OAuth de type Application de bureau.
2. Enregistrer le JSON dans ~/SmartCitySecrets/credentials.json hors du projet et de OneDrive. Réserver ce dossier au compte Windows du serveur.
3. Dans .env, conserver OTP_SECRET et définir EMAIL_MODE=gmail. GMAIL_CREDENTIALS_PATH et GMAIL_TOKEN_PATH permettent de modifier les chemins par défaut. Laisser DEFAULT_FROM_EMAIL et EMAIL_HOST_USER vides pour utiliser le compte autorisé.
4. Exécuter & $python manage.py autoriser_gmail sur le PC du serveur. Accepter le droit gmail.send dans le navigateur et vérifier la confirmation du terminal. Le jeton privé ~/SmartCitySecrets/token.json est renouvelé automatiquement. Relancer cette commande si Google révoque l’accès ou si le jeton de renouvellement expire.
5. Redémarrer Django. Ne jamais partager les fichiers JSON ni .env.

## Option SMTP

Pour utiliser SMTP, définir EMAIL_MODE=smtp et suivre les étapes suivantes.

1. Activer la validation en deux étapes sur le compte expéditeur. Consulter https://support.google.com/accounts/answer/185833?hl=fr si l’option est absente.
2. Ouvrir https://myaccount.google.com/apppasswords et créer un mot de passe d’application nommé Smart City. Le conserver en privé. Ne jamais utiliser le mot de passe de connexion Google.
3. Créer la configuration locale avec une clé aléatoire dédiée. Le bloc préserve un fichier existant. Si .env existe déjà, ajouter les champs manquants et générer une clé OTP_SECRET avec un gestionnaire de mots de passe (au moins 32 octets aléatoires).

~~~powershell
if (!(Test-Path .env)) {
    & $python -c "from pathlib import Path; import secrets; Path('.env').open('x', encoding='utf8').write(Path('.env.example').read_text().replace('OTP_SECRET=', 'OTP_SECRET='+secrets.token_urlsafe(48)))"
}
notepad.exe .env
~~~

4. Remplir EMAIL_HOST_USER et DEFAULT_FROM_EMAIL avec la même adresse Gmail complète. Mettre les 16 caractères du mot de passe d’application sans espaces dans EMAIL_HOST_PASSWORD. Garder la clé OTP_SECRET générée, EMAIL_HOST=smtp.gmail.com, EMAIL_PORT=587, EMAIL_USE_TLS=True et EMAIL_TIMEOUT=10. Enregistrer en UTF-8, sans guillemets ni commentaires en fin de ligne. Les variables système ont priorité. Redémarrer Django après toute modification.
5. Garder .env privé, y compris dans les dossiers synchronisés OneDrive. Si le répertoire est partagé, préférer les variables d’environnement privées du PC. Révoquer les mots de passe d’application de démonstration après validation.

## Démonstration avec emails réels

Utiliser de préférence une copie séparée du projet sans db.sqlite3. Les commandes suivantes créent ou modifient la base de cette copie. Sur une base existante, arrêter le serveur et effectuer une sauvegarde avant toute migration. Contrôler le plan avant de poursuivre.

~~~powershell
& $python manage.py migrate --plan
& $python manage.py migrate
& $python manage.py runserver 127.0.0.1:8000
~~~

1. Ouvrir http://127.0.0.1:8000/utilisateurs/ et créer un compte actif avec une adresse accessible. L’adresse de réception peut être celle de l’expéditeur.
2. Ouvrir une fenêtre privée, choisir « Mot de passe oublié ? », saisir cette adresse. Rester dans cette fenêtre pendant tout le parcours.
3. Relever le code dans le premier email et le coller dans les cases. Pour tester le renvoi, attendre 30 secondes et vérifier que seul le dernier code fonctionne.
4. Saisir deux fois un nouveau mot de passe robuste. Vérifier la redirection et le deuxième email avec l’heure de Tunis. Tester les deux mots de passe et vérifier qu’une session ouverte dans un autre navigateur demande de se reconnecter.
5. Modifier ensuite le mot de passe depuis le profil. Vérifier la réception d’une seule notification et la continuité de la session courante.

## Exploitation

Les codes durent 5 minutes avec 5 essais et une autorisation de 10 minutes après validation. Les plafonds glissants sont de 5 émissions par compte et 20 demandes par IP sur une heure. L’IP provient de REMOTE_ADDR. Vérifier la configuration du proxy avant un déploiement partagé. Les anciennes demandes sont purgées lors des demandes suivantes.

En cas d’absence de message, vérifier les indésirables, le compte actif, les quotas, le port sortant 587, la clé OTP_SECRET et les journaux du serveur. SMTPAuthenticationError indique un refus d’authentification. Un changement du mot de passe Google peut imposer de recréer le mot de passe d’application. La réponse publique reste générique. L’envoi SMTP se fait en arrière-plan dans le processus Django, sans file persistante ni reprise automatique. Un arrêt brutal peut perdre un envoi. Un échec de notification ne rétablit pas l’ancien mot de passe.

Le serveur de développement est destiné au test local. Avant une exposition publique, désactiver DEBUG, sécuriser les secrets Django et les cookies et utiliser HTTPS.
