$ErrorActionPreference='Stop'
function Fetch-Source($Repo, $Commit, $Destination) {
    git init -q $Destination
    git -C $Destination remote add origin "https://github.com/$Repo.git"
    if ($Destination -eq 'cr') {
        # Only the menu, its fonts, images and interaction sounds are used.
        git -C cr config remote.origin.promisor true
        git -C cr config remote.origin.partialclonefilter blob:none
        git -C cr sparse-checkout init --no-cone
        git -C cr sparse-checkout set --no-cone '/*' '!/pc/ui/public/music/' '!/pc/ui/themes/'
        if ($LASTEXITCODE) {throw 'Could not set overlay source selection'}
        git -C cr -c protocol.version=2 fetch --filter=blob:none --no-tags --depth 1 origin $Commit
    } else {
        git -C $Destination -c protocol.version=2 fetch --no-tags --depth 1 origin $Commit
    }
    if ($LASTEXITCODE) {throw "Fetch failed for $Repo"}
    git -C $Destination -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
    if ($LASTEXITCODE -or (git -C $Destination rev-parse HEAD) -ne $Commit) {throw "Unexpected $Repo revision"}
}
git config --global core.longpaths true
git config --global core.autocrlf false
Fetch-Source 'Linifadomra/Courage-Reborn' '0231aaf9041d5678ad2291be075773fc04e3794e' 'cr'
git -C cr submodule update --init --depth 1 --jobs 4 -- pc/external/siphon pc/external/rainfall pc/external/gcesfa pc/external/miniaudio
if ($LASTEXITCODE) {throw 'Missing dependency'}
./port/archive.ps1 -Directory cr/pc/external/gcesfa
Fetch-Source 'XboxEmulationHub/SDL3-uwp' 'a26646c48035f9829a9395a8b5fc8a048f5274b3' 'sdl'
