$ErrorActionPreference = 'Stop'
$work = Join-Path $env:RUNNER_TEMP 'TPAP'
$src = Join-Path $work ap
$sdk = Join-Path $work sdk
function checked { if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE)" } }
function checkout($url,$sha,$dir) {
    git init --quiet $dir
    checked
    git -C $dir fetch --depth=1 $url $sha
    checked
    git -C $dir -c advice.detachedHead=false checkout --quiet FETCH_HEAD
    checked
}
New-Item -ItemType Directory -Force $work | Out-Null
checkout 'https://github.com/noahsmaximum/dusklight-archipelago.git' '52facc0c0a354063dd3b4ec5d5d763ea8e65ea92' $src
checkout 'https://github.com/TwilitRealm/dusklight.git' '40457c6adb381928e4b5fef6ed459ed291edd5e2' $sdk
git -C $sdk submodule update --init --depth 1 extern/aurora
checked
python "$PSScriptRoot\build_integration.py" sdk --work $work
checked
$store = Get-ChildItem "$env:VCToolsInstallDir\lib" -Recurse -File -Filter 'msvcprt.lib' | Where-Object {
    $_.DirectoryName -match 'x64' -and [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($_.FullName)).Contains('MSVCP140_APP.dll')
} | Select-Object -First 1 -ExpandProperty DirectoryName
if (!$store) { throw "Microsoft x64 Store C++ runtime missing" }
# Start the linker with the Store runtime directory. The MSVC build environment
# provides the remaining Windows SDK libraries, host tools and compiler headers.
$env:LIB="$store;$env:LIB"
$tool = Join-Path $work 'xbox-options.cmake'
@'
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL" CACHE STRING "")
set(CMAKE_C_FLAGS_INIT "/D_WIN32_WINNT=0x0A00 /DWINAPI_FAMILY=WINAPI_FAMILY_APP")
set(CMAKE_CXX_FLAGS_INIT "/bigobj /EHsc /D_WIN32_WINNT=0x0A00 /DWINAPI_FAMILY=WINAPI_FAMILY_APP")
set(CMAKE_MODULE_LINKER_FLAGS_INIT "/APPCONTAINER /DYNAMICBASE /NXCOMPAT windowsapp.lib")
'@ | Set-Content $tool -Encoding ascii
cmake -S $src -B "$work\build" -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$tool" "-DDUSKLIGHT_DIR=$sdk" "-DDUSK_GAME_EXE=$work\host-stub.lib" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_SCAN_FOR_MODULES=OFF
checked
cmake --build "$work\build" --target archipelago --parallel 4
checked
$dll = Get-ChildItem "$work\build" -Recurse -File -Filter archipelago.dll | Select-Object -First 1
if (!$dll) { throw 'Archipelago module was not linked' }
Copy-Item $dll.FullName "$work\tp_archipelago_core.dll"
python "$src\tools\build_apworld.py" --out "$work\tp_dusklight.apworld"
checked
