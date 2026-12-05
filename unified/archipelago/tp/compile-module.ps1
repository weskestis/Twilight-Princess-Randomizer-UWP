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
python "$PSScriptRoot\stage_solo.py" "$src" "$PSScriptRoot\..\native"
checked
python "$PSScriptRoot\build_integration.py" sdk --work $work
checked
$store = Get-ChildItem "$env:VCToolsInstallDir\lib" -Recurse -File -Filter 'msvcprt.lib' | Where-Object {
    $_.DirectoryName -match 'x64' -and [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($_.FullName)).Contains('MSVCP140_APP.dll')
} | Select-Object -First 1 -ExpandProperty DirectoryName
if (!$store) { throw "Microsoft x64 Store C++ runtime missing" }
# Apply the Store import libraries only when linking the game module. CMake
# probes and build-time embedding helpers execute as ordinary host programs.
Add-Content "$src\CMakeLists.txt" 'target_link_directories(archipelago BEFORE PRIVATE "${TP_AP_STORE_CRT}")'
Add-Content "$src\CMakeLists.txt" 'target_link_libraries(archipelago PRIVATE "${DUSK_GAME_EXE}" windowsapp runtimeobject)'
$tool = Join-Path $work 'xbox-options.cmake'
@'
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL" CACHE STRING "")
set(CMAKE_C_FLAGS_INIT "/D_WIN32_WINNT=0x0A00 /DWINAPI_FAMILY=WINAPI_FAMILY_APP")
set(CMAKE_CXX_FLAGS_INIT "/bigobj /EHsc /Zc:__cplusplus /DNOMINMAX /D_WIN32_WINNT=0x0A00 /DWINAPI_FAMILY=WINAPI_FAMILY_APP")
set(CMAKE_MODULE_LINKER_FLAGS_INIT "/APPCONTAINER /DYNAMICBASE /NXCOMPAT windowsapp.lib")
'@ | Set-Content $tool -Encoding ascii
cmake -S $src -B "$work\build" -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$tool" "-DTP_AP_STORE_CRT=$store" "-DDUSKLIGHT_DIR=$sdk" "-DDUSK_GAME_EXE=$work\host-stub.lib" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_SCAN_FOR_MODULES=OFF
checked
cmake --build "$work\build" --target archipelago --parallel 4 -- -k 0
if ($LASTEXITCODE -ne 0) {
    $rsp = "$work\build\CMakeFiles\archipelago.rsp"
    if (Test-Path $rsp) { [regex]::Matches((Get-Content -Raw $rsp),'[^\s]+\.lib') | ForEach-Object { $_.Value } }
    throw 'Could not build the native gameplay module'
}
checked
$dll = Get-ChildItem "$work\build" -Recurse -File -Filter archipelago.dll | Select-Object -First 1
if (!$dll) { throw 'Archipelago module was not linked' }
Copy-Item $dll.FullName "$work\tp_archipelago_core.dll"
python "$src\tools\build_apworld.py" --out "$work\tp_dusklight.apworld"
checked
