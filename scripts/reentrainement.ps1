$ErrorActionPreference = 'Stop'
$racine = Split-Path -Parent $PSScriptRoot
$python = Join-Path $racine '.venv\Scripts\python.exe'
$manage = Join-Path $racine 'manage.py'
foreach ($fichier in @($manage, $python)) {
    if (-not (Test-Path -LiteralPath $fichier -PathType Leaf)) {
        throw "Fichier requis introuvable : $fichier"
    }
}

# Refuser tout argument inattendu, notamment une faute dans --dry-run.
$simulation = $false
$marqueur = $null
if ($args.Count -eq 1 -and $args[0] -in @('--dry-run', '-DryRun')) {
    $simulation = $true
} elseif ($args.Count -eq 2 -and $args[0] -eq '-Depuis') {
    $premiere = [datetime]::ParseExact($args[1], 'yyyyMMdd', [cultureinfo]::InvariantCulture)
    $jour = (Get-Date).Date
    $dimanche = $jour.AddDays(-[int]$jour.DayOfWeek)
    if ($dimanche -lt $premiere) { return }
    $semaine = $dimanche.ToString('yyyyMMdd', [cultureinfo]::InvariantCulture)
    $dossier = Join-Path $racine 'utilisateurs\.modeles_ia'
    $marqueur = Join-Path $dossier 'dernier_dimanche.txt'
    if ((Test-Path -LiteralPath $marqueur) -and
        (Get-Content -LiteralPath $marqueur -TotalCount 1) -eq $semaine) {
        return
    }
} elseif ($args.Count -ne 0) {
    throw 'Utilisation : reentrainement.ps1 [--dry-run]'
}

$db = Join-Path $racine 'db.sqlite3'
if (-not (Test-Path -LiteralPath $db -PathType Leaf)) {
    throw 'Base SQLite absente. Exécutez manage.py migrate depuis la racine.'
}
$arguments = @('-B', $manage, 'entrainer_modeles_ia', '--source', 'reel', '--si-possible')
if ($simulation) { $arguments += '--dry-run' }
Push-Location -LiteralPath $racine
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Échec Django (code $LASTEXITCODE)." }
    if ($marqueur) {
        [void][IO.Directory]::CreateDirectory($dossier)
        Set-Content -LiteralPath $marqueur -Value $semaine -Encoding Ascii
    }
} finally {
    Pop-Location
}
