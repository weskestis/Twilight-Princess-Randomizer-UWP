@echo off
setlocal
rem This generator runs on the CI host. Keep the console SDK libraries for the UWP target only.
set "LIB=%VCToolsInstallDir%lib\x64;%WindowsSdkDir%Lib\%WindowsSDKVersion%um\x64;%WindowsSdkDir%Lib\%WindowsSDKVersion%ucrt\x64;%LIB%"
set "RF=%CD%\cr\pc\external\rainfall"
set "SRC=%RF%\src\rainfall\render\common"
if not exist shader-test mkdir shader-test
pushd shader-test || exit /b 1
cl /nologo /EHsc /std:c++20 /utf-8 /I"%RF%\include" /I"%SRC%" /DPLATFORM_PC=1 /DTARGET_ARCHITECTURE=1 /Fe:generator.exe "..\port\rain\shader_smoke.cpp" "%SRC%\shader_gen_dialect.cpp" "%SRC%\shader_gen_common.cpp" "%SRC%\shader_cache_envelope.cpp" "%SRC%\shader_config_hash.cpp" || goto fail
generator.exe || goto fail
for %%p in (boot texture lit) do (
  fxc /nologo /O1 /T vs_5_1 /E main /Fo %%p.vs.cso %%p.vs || goto fail
  fxc /nologo /O1 /T ps_5_1 /E main /Fo %%p.ps.cso %%p.ps || goto fail
)
fxc /nologo /O1 /T ps_5_1 /E main /Fo palette.ps.cso palette.ps || goto fail
for %%p in (depth bloom) do (
  fxc /nologo /O1 /T vs_5_1 /E VSMain /Fo %%p.vs.cso %%p.vs || goto fail
  fxc /nologo /O1 /T ps_5_1 /E PSMain /Fo %%p.ps.cso %%p.ps || goto fail
)
echo Rainfall startup, depth, bloom, texture, lighting and palette DXBC shader tests passed
popd
exit /b 0
:fail
popd
exit /b 1
