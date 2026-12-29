# Installation locale Windows, PowerShell 5.1 ou 7
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $python = Join-Path $PWD '.venv\Scripts\python.exe'
    function Invoke-SmartCityPython {
        & $python @args
        if ($LASTEXITCODE -ne 0) { throw "Echec de Python ($LASTEXITCODE). Voir le diagnostic ci-dessus." }
    }
    $probe = 'import sys; print(sys.version.split()[0]); sys.exit(sys.version_info < (3,10))'
    if (!(Test-Path -LiteralPath '.venv')) {
        $found = $false
        foreach ($exe in 'python','py') {
            if (!(Get-Command $exe -CommandType Application -ErrorAction SilentlyContinue)) { continue }
            & $exe -c $probe
            if ($LASTEXITCODE -ne 0) { continue }
            & $exe -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw 'Creation du venv impossible.' }
            $found = $true
            break
        }
        if (!$found) { throw 'Installer Python 3.12 avec pip et venv (minimum 3.10).' }
    }
    if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw '.venv incomplet, conserve sans modification.' }
    Invoke-SmartCityPython -c $probe
    Invoke-SmartCityPython -m pip install --disable-pip-version-check -r requirements.txt
    Invoke-SmartCityPython -m pip check
    $config = @"
import os, secrets
from pathlib import Path
p = Path('.env')
lines = p.read_bytes().decode('utf-8-sig').splitlines(True) if p.exists() else []
changes = []
for entry in Path('.env.example').read_text(encoding='utf-8-sig').splitlines():
    key, sep, default = entry.partition('=')
    if not sep or not key.isidentifier() or os.getenv(key):
        continue
    i = next((i for i,s in enumerate(lines) if '=' in s and s.partition('=')[0].strip()==key), None)
    secret = key in ('OTP_SECRET','DJANGO_SECRET_KEY')
    if i is not None:
        if secret and not lines[i].partition('=')[2].strip():
            lines[i] = key+'='+secrets.token_urlsafe(48)+'\n'
            changes.append(key)
        continue
    if key == 'EMAIL_MODE' and (os.getenv('EMAIL_HOST_USER') or any(s.startswith('EMAIL_HOST_USER=') and s.partition('=')[2].strip() for s in lines)):
        default = 'smtp'
    if lines and not lines[-1].endswith('\n'):
        lines.append('\n')
    lines.append(key+'='+(secrets.token_urlsafe(48) if secret else default)+'\n')
    changes.append(key)
if changes:
    tmp = Path('.env.install-'+secrets.token_hex(8))
    with tmp.open('x',encoding='utf-8',newline='') as f:
        f.writelines(lines)
    tmp.replace(p)
    print('Champs locaux prepares :', ', '.join(changes))
"@
    $config | & $python -
    if ($LASTEXITCODE) { throw 'Preparation du fichier .env impossible.' }
    if ($env:DJANGO_SETTINGS_MODULE -and $env:DJANGO_SETTINGS_MODULE -ne 'config.settings') {
        throw 'Verifier DJANGO_SETTINGS_MODULE avant les migrations.'
    }
    Invoke-SmartCityPython manage.py check
    $exists = Test-Path -LiteralPath 'db.sqlite3'
    Invoke-SmartCityPython manage.py migrate --plan
    & $python manage.py migrate --check
    if ($LASTEXITCODE -eq 1) {
        if ($exists -and (Read-Host 'Base existante. Apres sauvegarde, saisir OUI pour appliquer le plan') -cne 'OUI') {
            Write-Warning 'Installation interrompue sans migration.'
            return
        }
        Invoke-SmartCityPython manage.py migrate --noinput
    } elseif ($LASTEXITCODE) { throw 'Verification des migrations impossible.' }
    $csv = 'utilisateurs/donnees_locales/connexions_demo.csv'
    $model = 'utilisateurs/.modeles_ia/demo_anomalie.joblib'
    if (!(Test-Path -LiteralPath $csv)) { Invoke-SmartCityPython manage.py generer_connexions_demo }
    if (!(Test-Path -LiteralPath $model)) {
        Invoke-SmartCityPython manage.py entrainer_modeles_ia --source demo
    }
    Invoke-SmartCityPython manage.py shell -c "from utilisateurs.services.ia.storage import charger_modele; charger_modele('anomalie','demo')"
    Write-Host 'Gmail facultatif : activer Gmail API, client OAuth de bureau dans ~/SmartCitySecrets/credentials.json, EMAIL_MODE=gmail.'
    Write-Host 'Puis .\.venv\Scripts\python.exe manage.py autoriser_gmail (voir README_INSTALLATION_UTILISATEURS.md).'
    Write-Host 'Aucune tache Windows installee.'
} finally {
    Pop-Location
}
