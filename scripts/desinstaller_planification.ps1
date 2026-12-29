$ErrorActionPreference = 'Stop'
$nom = 'SmartCity_Reentrainement_IA'
$tache = Get-ScheduledTask -TaskPath '\' | Where-Object { $_.TaskName -eq $nom }
if ($tache) {
    Unregister-ScheduledTask -TaskPath '\' -TaskName $nom -Confirm:$false
    Write-Host "Tâche $nom désinstallée. Les données et modèles sont conservés."
} else {
    Write-Host "Tâche $nom déjà absente."
}
