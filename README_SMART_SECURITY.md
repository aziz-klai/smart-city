# Smart Security AI sous Windows

Après la récupération de la branche `main`, ouvrir Windows PowerShell 5.1 à la racine du projet (le dossier de `manage.py`). Les scripts retrouvent ce dossier à partir de leur propre emplacement. Aucune activation du venv n’est requise.

La planification est facultative. Django et la détection fonctionnent indépendamment du Planificateur de tâches. Les commandes ci-dessous concernent uniquement IsolationForest.

## 1. Préparer le poste

Utiliser Python 3.12 avec le lanceur Windows `py`. Sur une nouvelle machine, créer le venv local. Sur un poste déjà configuré, conserver le venv compatible.

~~~powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate
~~~

Appliquer les migrations existantes sur la base locale prévue pour l’intégration. Sauvegarder une base existante avant toute migration. Aucun `makemigrations` n’est nécessaire pour la planification. Créer un administrateur uniquement sur une nouvelle installation qui en a besoin.

~~~powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
~~~

Pour comparer des entraînements, utiliser les mêmes versions sur les différents postes. Versions relevées sur le poste de développement pour la partie IA, à installer si disponibles sur votre index de paquets.

~~~powershell
.\.venv\Scripts\python.exe -m pip install "scikit-learn==1.10.0" "numpy==2.5.5" "scipy==1.18.1" "joblib==1.6.0" "tzdata==2026.6"
.\.venv\Scripts\python.exe -m pip check
~~~

Si ces versions ne sont pas disponibles, utiliser un environnement commun compatible avec `requirements.txt` et entraîner localement le modèle. Les métriques peuvent varier selon les versions. Charger uniquement des fichiers joblib de confiance.

## 2. Initialiser la démonstration

Le CSV, les modèles et le venv sont exclus du dépôt. Sur une nouvelle installation, ces deux commandes reproduisent la période de référence de 90 jours avec la graine 42. Elles remplacent les fichiers de démonstration locaux. Les ignorer si le CSV et le modèle sont déjà prêts.

~~~powershell
.\.venv\Scripts\python.exe manage.py generer_connexions_demo --jours 90 --seed 42 --fin 2026-12-26
.\.venv\Scripts\python.exe manage.py entrainer_modeles_ia --source demo
~~~

Le fichier produit est `utilisateurs\.modeles_ia\demo_anomalie.joblib`. Il sert de secours pour les nouvelles tentatives quand le modèle réel est absent ou incompatible.

Pour lancer le serveur local dans une autre fenêtre PowerShell à la racine du projet, activer le mode de démonstration uniquement si souhaité.

~~~powershell
$env:SMARTCITY_AI_DEMO_MODE = "True"
.\.venv\Scripts\python.exe manage.py runserver
~~~

Se connecter comme administrateur et ouvrir [Smart Security AI](http://127.0.0.1:8000/utilisateurs/activite-securite-ia/).

## 3. Tester sans entraîner

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\reentrainement.ps1 --dry-run
~~~

Équivalent Django pour vérifier uniquement la source réelle et le seuil.

~~~powershell
.\.venv\Scripts\python.exe manage.py entrainer_modeles_ia --source reel --dry-run
~~~

Le contrôle compte les tentatives de JournalConnexion sans entraîner ni écrire de modèle. Une base vide après migration est normale. Le CSV de démonstration ne compte jamais pour le seuil réel.

## 4. Installer ou mettre à jour la tâche (facultatif)

Vérifier le fuseau horaire Windows avec `Get-TimeZone`. La tâche utilise minuit **local Windows**. Pour une exécution à minuit à Tunis, vérifier que l’ordinateur utilise le fuseau de Tunis. Le script ne modifie aucun fuseau.

Utiliser une session Windows normale, avec le compte qui exécutera la tâche. Le compte doit pouvoir lire le projet et la base SQLite, écrire dans `utilisateurs\.modeles_ia` et enregistrer une tâche utilisateur. Si la stratégie du poste empêche cette création, consulter l’administrateur Windows. Le paramètre RemoteSigned s’applique au processus lancé uniquement.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\installer_planification.ps1
~~~

- Nom unique à la racine du Planificateur : `SmartCity_Reentrainement_IA`. Une réinstallation met à jour la même tâche et fixe la première échéance au prochain dimanche. Relancer l’installateur après déplacement du projet. Une seule copie du projet par poste doit gérer ce nom.
- Exécution hebdomadaire le dimanche à 00 h 00, avec privilèges limités et session interactive. Aucun mot de passe enregistré. Django n’a pas besoin de tourner.
- Si le PC est éteint, la tâche attend sa disponibilité et une session ouverte du compte choisi. Un déclencheur à l’ouverture de session vérifie le dernier dimanche échu. Le PC n’est pas réveillé. Plusieurs semaines manquées donnent lieu à un seul rattrapage.
- Sous 30 tentatives, l’échéance est ignorée normalement. Dès 30 tentatives, seul `reel_anomalie.joblib` est remplacé après écriture complète. Le seuil technique ne garantit pas la qualité du modèle.
- Le marqueur local `utilisateurs\.modeles_ia\dernier_dimanche.txt` mémorise le dimanche traité ou ignoré pour historique insuffisant. Une erreur Django laisse l’échéance à réessayer. Les lancements simultanés de la tâche sont ignorés.

## 5. Vérifier la tâche

~~~powershell
$nom = 'SmartCity_Reentrainement_IA'
$tache = Get-ScheduledTask -TaskName $nom -TaskPath '\'
$tache | Select-Object TaskName, State
$tache.Principal | Select-Object UserId, LogonType, RunLevel
$tache.Triggers | Format-List StartBoundary, DaysOfWeek, WeeksInterval, UserId
$tache.Settings | Select-Object StartWhenAvailable, MultipleInstances
$tache.Actions | Format-List Execute, Arguments, WorkingDirectory
Get-ScheduledTaskInfo -TaskName $nom -TaskPath '\' | Select-Object LastRunTime, LastTaskResult, NextRunTime
Get-ChildItem .\utilisateurs\.modeles_ia -ErrorAction SilentlyContinue
~~~

Après exécution, un code 0 indique une fin normale, y compris si aucune échéance n’était due ou si le seuil manquait. Vérifier aussi la date du fichier réel. Pour entraîner immédiatement sans attendre dimanche, la commande suivante remplace le modèle réel si le seuil est atteint. Elle est facultative et indépendante du marqueur.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\reentrainement.ps1
~~~

## 6. Désinstaller uniquement la tâche

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\desinstaller_planification.ps1
Get-ScheduledTask -TaskPath '\' | Where-Object TaskName -eq 'SmartCity_Reentrainement_IA'
~~~

La dernière commande ne doit retourner aucune tâche. La désinstallation fonctionne même sans venv ou sans base. Elle conserve les modèles, les journaux et le projet.
