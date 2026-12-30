param([switch]$UseExisting)

$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$wheelDir = Join-Path $PSScriptRoot 'offline\wheels-py310'
$requirements = Join-Path $projectRoot 'requirements-linux.txt'
$archive = Join-Path $projectRoot 'wiir-ko-ubuntu2204-py310-offline.tar.gz'

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw 'Na komputerze przygotowujacym pakiet potrzebny jest Python Launcher (py).'
}
New-Item -ItemType Directory -Force -Path $wheelDir | Out-Null

if (-not $UseExisting) {
    & py -3.13 -m pip download --only-binary=:all: `
        --platform manylinux_2_35_x86_64 --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 `
        --python-version 3.10 --implementation cp --abi cp310 `
        --dest $wheelDir -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'Nie udalo sie pobrac wszystkich pakietow Linux/Python 3.10.' }
}

& py -3.13 -m pip install --dry-run --ignore-installed --no-index `
    --find-links $wheelDir --only-binary=:all: `
    --platform manylinux_2_35_x86_64 --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 `
    --python-version 3.10 --implementation cp --abi cp310 `
    -r $requirements
if ($LASTEXITCODE -ne 0) { throw 'Lokalny katalog nie zawiera wszystkich pakietow Linux/Python 3.10.' }

$wheels = @(Get-ChildItem -LiteralPath $wheelDir -Filter '*.whl' | Sort-Object Name)
$checksums = foreach ($wheel in $wheels) {
    $hash = (Get-FileHash -LiteralPath $wheel.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $($wheel.Name)"
}
[System.IO.File]::WriteAllText(
    (Join-Path $wheelDir 'SHA256SUMS'),
    (($checksums -join "`n") + "`n"),
    [System.Text.Encoding]::ASCII
)

Push-Location $projectRoot
try {
    & tar -czf $archive `
        --exclude='./.git' --exclude='./.venv' --exclude='./.venv-local' `
        --exclude='./.venv-runtime' --exclude='./venv' `
        --exclude='./.collected-static' --exclude='./deployment/backups' `
        --exclude='./logger' `
        --exclude='./PoliceUnitsMaintenanceCards/.env' --exclude='./db.sqlite3' `
        --exclude='./testowa.sqlite3' `
        --exclude='./wiir-ko-ubuntu2204-py310-offline.tar.gz' `
        --exclude='./wiir-ko-ubuntu2204-py310-offline.tar.gz.sha256' `
        --exclude='__pycache__' .
    if ($LASTEXITCODE -ne 0) { throw 'Nie udalo sie utworzyc archiwum wdrozeniowego.' }
} finally {
    Pop-Location
}
$archiveHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
[System.IO.File]::WriteAllText(
    "$archive.sha256",
    "$archiveHash  $(Split-Path -Leaf $archive)`n",
    [System.Text.Encoding]::ASCII
)
Write-Host "Pakiet Ubuntu 22.04 / Python 3.10 gotowy. Kola: $($wheels.Count). Archiwum: $archive"
