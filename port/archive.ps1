param([Parameter(Mandatory)][string]$Directory)
$ErrorActionPreference = 'Stop'
# GCESFA #57 protects filesystem metadata from legacy bytes in nested archive names.
$pin = '0912a26a1cd6193c05b1b2507cd8c2fd51845c15'
if (!(Test-Path "$Directory/.git")) {
    git init -q "$Directory"
    if ($LASTEXITCODE) { throw 'Could not initialize the archive reader' }
    git -C "$Directory" remote add origin https://github.com/Linifadomra/gcesfa.git
    if ($LASTEXITCODE) { throw 'Could not set GCESFA origin' }
}
git -C "$Directory" fetch --no-tags --depth 1 origin $pin
if ($LASTEXITCODE) { throw 'GCESFA fetch failed' }
git -C "$Directory" -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
if ($LASTEXITCODE -or (git -C "$Directory" rev-parse HEAD) -ne $pin) { throw 'Wrong GCESFA revision' }
git -C "$Directory" submodule update --init --recursive --depth 1
if ($LASTEXITCODE) { throw 'Missing ESFA' }
Write-Host "Using GCESFA $pin"
