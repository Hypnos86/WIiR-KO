param([switch]$UseExisting)

$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$wheelDir = Join-Path $PSScriptRoot 'offline\wheels'
$runtimeDir = Join-Path $PSScriptRoot 'offline\python'
$runtimeName = 'cpython-3.13.18+20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz'
$runtimeHash = 'ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7'
$runtimeUrl = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz'

if (-not (Test-Path -LiteralPath $python)) {
    throw "Brak $python. Najpierw utworz lokalne srodowisko .venv."
}
New-Item -ItemType Directory -Force -Path $wheelDir, $runtimeDir | Out-Null

if (-not $UseExisting) {
    & $python -m pip download --only-binary=:all: `
        --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 `
        --python-version 3.13 --implementation cp --abi cp313 `
        --dest $wheelDir -r (Join-Path $projectRoot 'requirements-linux.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Nie udalo sie pobrac wszystkich pakietow Linuksa.' }
}

& $python -m pip install --dry-run --ignore-installed --no-index `
    --find-links $wheelDir --only-binary=:all: `
    --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 `
    --python-version 3.13 --implementation cp --abi cp313 `
    -r (Join-Path $projectRoot 'requirements-linux.txt')
if ($LASTEXITCODE -ne 0) { throw 'Lokalny katalog nie zawiera wszystkich wymaganych pakietow Linuksa.' }

$runtimePath = Join-Path $runtimeDir $runtimeName
if (-not (Test-Path -LiteralPath $runtimePath)) {
    if ($UseExisting) { throw "Brak $runtimePath. Uruchom skrypt bez -UseExisting na komputerze z internetem." }
    Invoke-WebRequest -Uri $runtimeUrl -OutFile $runtimePath
}
$actualHash = (Get-FileHash -LiteralPath $runtimePath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $runtimeHash) { throw "Niezgodna suma SHA-256 pliku $runtimeName" }
[System.IO.File]::WriteAllText(
    (Join-Path $runtimeDir 'python.sha256'),
    "$runtimeHash  $runtimeName`n",
    [System.Text.Encoding]::ASCII
)

$checksums = foreach ($wheel in (Get-ChildItem -LiteralPath $wheelDir -Filter '*.whl' | Sort-Object Name)) {
    $hash = (Get-FileHash -LiteralPath $wheel.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $($wheel.Name)"
}
[System.IO.File]::WriteAllText(
    (Join-Path $wheelDir 'SHA256SUMS'),
    (($checksums -join "`n") + "`n"),
    [System.Text.Encoding]::ASCII
)

$archive = Join-Path $projectRoot 'wiir-ko-linux-offline.tar.gz'
Push-Location $projectRoot
try {
    & tar -czf $archive `
        --exclude='./.git' --exclude='./.venv' --exclude='./.collected-static' `
        --exclude='./deployment/runtime' --exclude='./logger' `
        --exclude='./PoliceUnitsMaintenanceCards/.env' --exclude='./testowa.sqlite3' `
        --exclude='./wiir-ko-linux-offline.tar.gz' --exclude='__pycache__' .
    if ($LASTEXITCODE -ne 0) { throw 'Nie udalo sie utworzyc archiwum wdrozeniowego.' }
} finally {
    Pop-Location
}
Write-Host "Pakiet offline gotowy. Kola: $($checksums.Count). Archiwum: $archive"
