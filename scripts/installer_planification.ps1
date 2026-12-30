$ErrorActionPreference = 'Stop'
$racine = Split-Path -Parent $PSScriptRoot
$python = Join-Path $racine '.venv\Scripts\python.exe'
$manage = Join-Path $racine 'manage.py'
foreach ($fichier in @($manage, $python)) {
    if (-not (Test-Path -LiteralPath $fichier -PathType Leaf)) {
        throw "Fichier requis introuvable : $fichier"
    }
}

$nom = 'SmartCity_Reentrainement_IA'
$scriptIA = Join-Path $PSScriptRoot 'reentrainement.ps1'
if (-not (Test-Path -LiteralPath $scriptIA -PathType Leaf)) { throw "Script absent : $scriptIA" }
$compte = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$hotePS = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$jour = (Get-Date).Date
$premiere = $jour.AddDays(7 - [int]$jour.DayOfWeek)
$dateDebut = $premiere.ToString('yyyyMMdd', [cultureinfo]::InvariantCulture)
$arguments = '-NoLogo -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "{0}" -Depuis {1}' -f $scriptIA, $dateDebut
$action = New-ScheduledTaskAction -Execute $hotePS -Argument $arguments -WorkingDirectory $racine
$hebdo = New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 -DaysOfWeek Sunday -At $premiere
# Si la session était fermée à minuit, le script vérifie la dernière échéance à la reconnexion.
$rattrapage = New-ScheduledTaskTrigger -AtLogOn -User $compte
$identite = New-ScheduledTaskPrincipal -UserId $compte -LogonType Interactive -RunLevel Limited
$options = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskPath '\' -TaskName $nom -Action $action -Principal $identite `
    -Trigger @($hebdo, $rattrapage) -Settings $options -Force `
    -Description 'Smart City : IsolationForest sur les journaux réels, dimanche à minuit avec rattrapage.' | Out-Null
Write-Host "Tâche $nom installée ou mise à jour pour $compte. Première échéance : $($premiere.ToString('dd/MM/yyyy HH:mm')) (heure locale)."
