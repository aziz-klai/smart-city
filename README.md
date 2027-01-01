# Smart City — Tester le module Utilisateurs

**Guide de l’équipe · Sprint 3 · Windows et PowerShell**

Pour tester l’IA et la gestion des comptes, suivez les étapes 1 à 4. Pour recevoir un vrai code par e-mail, ajoutez l’étape 5. Les tests automatiques de l’étape 6 fonctionnent sans Gmail.

> Git partage le code. Chaque PC génère son modèle de démonstration et conserve sa propre configuration d’envoi. Si vous utilisez tous la même instance de Smart City, seul le PC qui exécute Django doit être configuré pour envoyer les e-mails.

## 1. Récupérer la version intégrée

Préparez Git, Python 3.12 avec pip et une connexion Internet. Ouvrez PowerShell dans le dossier où vous souhaitez placer le projet.

**Pour une première installation**, créez une copie de test de `main`. Cette commande laisse votre dossier de travail habituel intact.

```powershell
git clone --branch main https://github.com/aziz-klai/smart-city.git SmartCity-Test
Set-Location .\SmartCity-Test
```

**Si vous avez déjà le projet**, ouvrez le dossier contenant `manage.py` et lancez `git status -sb`. Si des fichiers sont modifiés ou en attente, gardez votre travail et utilisez la copie de test ci-dessus dans un dossier parent. Si votre copie est propre, exécutez ces commandes une par une.

```powershell
git switch main
git pull --ff-only origin main
```

En cas d’erreur Git, arrêtez-vous. Ne forcez pas la mise à jour.

## 2. Installer et démarrer

Fermez le serveur Django s’il tourne. Sauvegardez la base locale avant les migrations.

```powershell
if (Test-Path .\db.sqlite3) {
    Copy-Item .\db.sqlite3 "..\backup_smartcity_$(Get-Date -Format yyyyMMdd_HHmmss).sqlite3" -ErrorAction Stop
}
```

Si la sauvegarde échoue, corrigez l’erreur avant de continuer. Lancez ensuite le script depuis le dossier qui contient `manage.py`.

```powershell
powershell.exe -NoProfile -File .\scripts\installer_module_utilisateurs.ps1
```

Le script prépare l’environnement Python et le fichier local `.env`, installe les dépendances, affiche les migrations et crée les données et le modèle de démonstration s’ils manquent. Si le script demande une confirmation, vérifiez la sauvegarde et saisissez **OUI** en majuscules.

Vérifiez l’installation. La deuxième commande doit se terminer sans erreur.

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate --check
```

Si vous n’avez aucun compte administrateur local, créez-en un et suivez les indications du terminal.

```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
```

Démarrez le serveur et laissez le terminal ouvert.

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

Ouvrez [Smart City sur votre PC](http://127.0.0.1:8000/). Pour les prochaines sessions, relancez simplement le serveur depuis le même dossier.

## 3. Vérifier les comptes et les droits

Utilisez un compte administrateur dans la fenêtre normale et un compte de test dans une fenêtre privée. Choisissez une adresse e-mail que vous pouvez consulter. Réservez un second compte jetable aux tests de suppression.

| À tester | Action | Résultat attendu |
|---|---|---|
| Inscription et connexion | Inscrivez le compte de test, déconnectez-vous puis reconnectez-vous. | Le compte donne accès à son espace avec les bons identifiants. |
| Profil | Modifiez une information autorisée, enregistrez puis rechargez la page. | La modification reste visible. |
| Gestion des utilisateurs | Comme administrateur, ajoutez un compte jetable, consultez sa fiche et modifiez son nom. | La liste et la fiche affichent la modification. |
| Recherche, filtres et statistiques | Recherchez le compte, filtrez par rôle ou statut puis retirez le filtre. | Les lignes correspondent au filtre et la liste complète revient. Vérifiez les totaux sur la période ou le périmètre indiqué. |
| Export | Lancez l’export proposé depuis la liste et ouvrez le fichier. | Le fichier est lisible et contient les colonnes attendues. |
| Désactivation | Désactivez le compte jetable puis tentez une nouvelle connexion avec ce compte. | La connexion est refusée. |
| Suppression | Supprimez uniquement le compte jetable et confirmez. | Le compte disparaît de la liste. |
| Droits | Avec le compte standard, essayez d’ouvrir la page de sécurité réservée à l’administration. | Les données d’administration restent inaccessibles. |

## 4. Tester Smart Security AI

### A. Démonstration avec des profils fictifs

Connectez-vous comme administrateur. Ouvrez **Sécurité des connexions**, choisissez **Tout l’historique** et activez **Mode démonstration**. Cliquez sur **Réinitialiser** pour commencer avec une session de démonstration vide. Les incidents historiques simulés peuvent rester visibles.

- [ ] **Connexion habituelle** — Cliquez sur **Tester la détection IA**, choisissez **Agent 001**, puis **Connexion habituelle** et **Analyser la connexion**. Vérifiez qu’aucune nouvelle alerte à traiter n’apparaît.
- [ ] **Connexion inhabituelle** — Recommencez avec le même agent et le scénario inhabituel. Vérifiez le niveau de risque et les motifs affichés. Si le menu propose un scénario dédié aux notifications, utilisez-le pour la suite.
- [ ] **Notification** — Fermez la fenêtre et ouvrez la cloche **Démo**. Vérifiez que l’agent et l’heure correspondent à l’alerte du tableau.
- [ ] **Fausse alerte** — Ouvrez l’alerte et cliquez sur **Fausse alerte**. Rechargez la page. Si c’était la seule alerte en attente, le compteur doit revenir à zéro. La ligne peut rester dans l’historique avec un statut traité.
- [ ] **Anomalie confirmée** — Générez une nouvelle alerte, ouvrez **Voir détails** et confirmez l’anomalie. Vérifiez qu’elle quitte les alertes à traiter.
- [ ] **Filtre et remise à zéro** — Changez de période, revenez à **Tout l’historique**, puis réinitialisez la démonstration. Vérifiez que les alertes de session sont effacées.

Les chiffres dépendent du jeu de données généré. Comparez les compteurs avant et après chaque action.

### B. Journaux réels

1. Désactivez **Mode démonstration** et relevez le nombre de tentatives analysées sur **Tout l’historique**.
2. Dans la fenêtre privée, déconnectez le compte de test. Faites un essai avec un mot de passe incorrect, puis connectez-vous avec le bon.
3. Actualisez le tableau administrateur. Vérifiez que les tentatives sont enregistrées et que les profils fictifs ont disparu.

**Il est normal de ne pas toujours obtenir une alerte immédiate.** Le système a besoin d’un historique pour évaluer les habitudes. Un échec isolé ne suffit pas à prouver une anomalie.

Pour contrôler si les données réelles permettent un entraînement, ouvrez un deuxième terminal dans le même dossier.

```powershell
.\.venv\Scripts\python.exe manage.py entrainer_modeles_ia --source reel --dry-run
```

Cette vérification ne remplace aucun modèle. Si les données sont suffisantes et que vous souhaitez entraîner le modèle réel sur votre copie de test, relancez la commande sans `--dry-run`. La planification Windows est facultative et séparée. Consultez `README_SMART_SECURITY.md` avant de l’activer.

## 5. Tester « Mot de passe oublié » avec un vrai e-mail

**Qui doit configurer Gmail ?** La personne qui lance Django sur son PC. Le destinataire doit seulement avoir un compte Smart City actif dans la base utilisée et accès à son adresse e-mail. Il n’a pas besoin de projet Google Cloud.

### Préparer l’expéditeur une fois par installation

Si les e-mails partent déjà depuis cette installation, passez directement au test. Sinon, arrêtez Django avec **Ctrl+C**.

1. Dans [Google Cloud](https://console.cloud.google.com/), sélectionnez votre projet et activez **Gmail API**.
2. Configurez le consentement OAuth. Si le projet est en mode test, ajoutez votre adresse Gmail d’expédition aux utilisateurs tests.
3. Dans **Google Auth Platform → Clients**, créez un client **Application de bureau** et téléchargez son fichier JSON.
4. Créez le dossier personnel ci-dessous. Placez-y le fichier téléchargé sous le nom exact `credentials.json`.

```powershell
New-Item -ItemType Directory -Force -Path "$HOME\SmartCitySecrets"
```

Dans le fichier `.env` à la racine du projet, modifiez uniquement ces trois lignes. Conservez les clés déjà générées.

```dotenv
EMAIL_MODE=gmail
EMAIL_HOST_USER=
DEFAULT_FROM_EMAIL=
```

Autorisez le compte expéditeur dans le navigateur et vérifiez la confirmation du terminal. L’application doit demander uniquement le droit d’envoyer des e-mails. Redémarrez ensuite Django.

```powershell
.\.venv\Scripts\python.exe manage.py autoriser_gmail
.\.venv\Scripts\python.exe manage.py runserver
```

Le fichier `token.json` reste sur le PC autorisé. Ne partagez jamais les fichiers Gmail, le fichier `.env`, la base locale, les mots de passe ou les codes OTP. Pour les autres options d’envoi, consultez `README_RECUPERATION_MDP.md`.

### Vérifier le parcours complet

- [ ] Déconnectez-vous du compte de test, cliquez sur **Mot de passe oublié** et saisissez l’adresse de ce compte.
- [ ] Vérifiez la réception du code à six chiffres. Le message affiché sur le site reste volontairement générique.
- [ ] Essayez une fois un code incorrect. Vérifiez que le changement de mot de passe reste impossible.
- [ ] Saisissez le bon code dans les cinq minutes, choisissez un nouveau mot de passe et confirmez.
- [ ] Vérifiez la réception du second e-mail annonçant le changement.
- [ ] Vérifiez que l’ancien mot de passe échoue puis que le nouveau fonctionne.
- [ ] Pour tester l’expiration séparément, demandez un autre code, laissez passer plus de cinq minutes et vérifiez son refus. Utilisez **Renvoyer** après le délai affiché et saisissez le dernier code reçu.

## 6. Lancer les tests automatiques sans Gmail

Dans un deuxième terminal ouvert à la racine du projet, lancez les tests du module avec les paramètres de test isolés.

```powershell
.\.venv\Scripts\python.exe manage.py test utilisateurs --settings=config.test_recuperation --noinput
```

Le résultat attendu est **OK**. Pour vérifier aussi les autres modules du projet, relancez la commande en retirant le mot `utilisateurs`. Ces tests permettent de contrôler la logique OTP sans envoyer de vrai message. Seule l’étape 5 valide la réception dans une boîte e-mail.

## 7. En cas de problème

| Symptôme | Vérification |
|---|---|
| Script introuvable | Vérifiez que le dossier contient `manage.py` et `scripts`, puis contrôlez la branche avec `git branch --show-current`. |
| Table ou colonne absente | Arrêtez le serveur, sauvegardez la base et relancez l’installation pour contrôler les migrations. |
| Menu de sécurité absent | Vérifiez les droits du compte administrateur. |
| Démonstration vide | Sélectionnez **Tout l’historique**. Vérifiez le résultat du script et la présence de `utilisateurs/donnees_locales/connexions_demo.csv` et `utilisateurs/.modeles_ia/demo_anomalie.joblib`. |
| Alerte encore visible | Vérifiez son statut et le compteur des alertes en attente après actualisation. Signalez le problème si elle reste **À traiter**. |
| Aucun e-mail reçu | Vérifiez l’adresse du compte local, les indésirables et le terminal Django. Si l’autorisation Gmail a expiré, arrêtez Django, relancez `autoriser_gmail` puis redémarrez le serveur. |

**Compte rendu à partager avec l’équipe**

```text
Version testée (git rev-parse --short HEAD) =
Comptes et droits =
Démo IA et traitement des alertes =
Journaux réels =
Tests automatiques =
OTP et notification par e-mail = réussi / échec / non testé
En cas d’échec, étape, résultat attendu et résultat observé =
```

Masquez les données personnelles et les secrets avant de joindre une capture. Aucun push Git n’est nécessaire pour effectuer ces tests.
