$ErrorActionPreference='Stop'
function Fetch-Source($Repo, $Commit, $Destination) {
    git init -q $Destination
    git -C $Destination remote add origin "https://github.com/$Repo.git"
    git -C $Destination -c protocol.version=2 fetch --no-tags --depth 1 origin $Commit
    if ($LASTEXITCODE) {throw "Fetch failed for $Repo"}
    git -C $Destination -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
    if ($LASTEXITCODE -or (git -C $Destination rev-parse HEAD) -ne $Commit) {throw "Unexpected $Repo revision"}
}
git config --global core.longpaths true
git config --global core.autocrlf false
Fetch-Source 'Linifadomra/Courage-Reborn' '0231aaf9041d5678ad2291be075773fc04e3794e' 'cr'
git -C cr submodule update --init --depth 1 --jobs 4 -- pc/external/siphon pc/external/rainfall pc/external/gcesfa pc/external/miniaudio
if ($LASTEXITCODE) {throw 'Missing dependency'}
git -C cr/pc/external/gcesfa submodule update --init --recursive --depth 1
if ($LASTEXITCODE) {throw 'Missing esfa'}
Fetch-Source 'XboxEmulationHub/SDL3-uwp' 'a26646c48035f9829a9395a8b5fc8a048f5274b3' 'sdl'
