$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$work=Join-Path $env:RUNNER_TEMP tp-mode-proof
$layout=Join-Path $work layout
$source=$PSScriptRoot
$unified=Split-Path (Split-Path $source)
$native=Join-Path $unified 'archipelago/native'
$tp=Join-Path $unified 'archipelago/tp'
New-Item -ItemType Directory -Force "$layout/Native/twilight","$work/headers/nlohmann" | Out-Null
Set-Location $work
function Run([string]$command,[string[]]$arguments) { & $command @arguments; if($LASTEXITCODE){throw "$command exited $LASTEXITCODE"} }
Run gh @('run','download',$env:SOURCE_RUN,'--repo',$env:GITHUB_REPOSITORY,'-n','zelda-tp-ap-native-x64','-D',"$work/pair")
Copy-Item "$work/pair/TwilightPrincessRandomizer.exe" "$layout/Native/twilight"
Copy-Item "$work/pair/tp_archipelago_core.dll" $layout
foreach($name in 'TwilightPrincessRandomizer.exe','tp_archipelago_core.dll'){Write-Host "$name $((Get-FileHash "$work/pair/$name").Hash)"}
Run python @('-m','pip','install','--disable-pip-version-check','pefile==2024.8.26')
Run python @("$source/imports.py","$work/pair/tp_archipelago_core.dll","$work/game-imports.json")
Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/nlohmann/json/v3.10.5/single_include/nlohmann/json.hpp' -OutFile "$work/headers/nlohmann/json.hpp"
if((Get-FileHash "$work/headers/nlohmann/json.hpp").Hash.ToLower() -ne 'e832d339d9e0c042e7dff807754769d778cf5d6ae9730ce21eed56de99cb5e86'){throw 'Unexpected JSON header'}
$sdk=Join-Path $env:WindowsSdkDir "bin/$($env:WindowsSDKVersion.TrimEnd('\'))/x64"
$store=Join-Path $env:VCToolsInstallDir 'lib/x64/store'
$inc=Join-Path $env:WindowsSdkDir "Include/$($env:WindowsSDKVersion.TrimEnd('\'))/cppwinrt"
Run cl @('/nologo','/EHsc','/std:c++20','/MD','/O1','/DNOMINMAX','/DUNICODE','/D_UNICODE','/DWINAPI_FAMILY=WINAPI_FAMILY_APP',"/I$inc","/I$native","/I$tp","/I$work/headers","$source/native_mode.cpp",'/link',"/libpath:$store",'windowsapp.lib','/nodefaultlib:kernel32.lib','/subsystem:windows','/machine:x64','/appcontainer',"/out:$layout/ModeProof.exe")
Copy-Item "$source/AppxManifest.xml" $layout
Add-Type -AssemblyName System.Drawing
foreach($pair in @(@('Square150',150),@('Square44',44),@('Store',50))){
  $b=New-Object Drawing.Bitmap($pair[1],$pair[1])
  $b.Save("$layout/$($pair[0]).png",[Drawing.Imaging.ImageFormat]::Png); $b.Dispose()
}
$cert=New-SelfSignedCertificate -Type Custom -Subject 'CN=Zelda Twilight Mode Proof' -KeyUsage DigitalSignature -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3','2.5.29.19={text}') -CertStoreLocation Cert:\CurrentUser\My
Export-Certificate -Cert $cert -FilePath "$work/probe.cer" | Out-Null
Import-Certificate -FilePath "$work/probe.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
Run "$sdk/makeappx.exe" @('pack','/o','/d',$layout,'/p',"$work/probe.msix")
Run "$sdk/signtool.exe" @('sign','/fd','SHA256','/sha1',$cert.Thumbprint,"$work/probe.msix")
$libs=@(Get-ChildItem 'C:\Program Files (x86)\Microsoft SDKs\Windows Kits\10\ExtensionSDKs\Microsoft.VCLibs' -Recurse -Filter 'Microsoft.VCLibs.x64.14.00.appx' | Where-Object FullName -like '*Retail*')
foreach($appx in $libs) {
  if((Get-FileHash $appx.FullName).Hash.ToLower() -eq '9c17b521f9d690a1f504da5108ed6eec5669eb3a8fd1331eef43e40d84e74283' -and !(Get-AppxPackage Microsoft.VCLibs.140.00 | Where-Object { $_.Architecture -eq 'X64' -and [version]$_.Version -ge [version]'14.0.33519.0'})) {Add-AppxPackage $appx.FullName}
}
Add-AppxPackage "$work/probe.msix"
$pkg=Get-AppxPackage WesKestis.ZeldaTwilightModeProof
$local=Join-Path $env:LOCALAPPDATA "Packages/$($pkg.PackageFamilyName)/LocalState"
New-Item -ItemType Directory -Force $local | Out-Null
Copy-Item "$work/game-imports.json" $local
Add-Type -Path "$unified/probe/activate.cs"
[void][StartProbe]::Run("$($pkg.PackageFamilyName)!Proof")
$deadline=[DateTime]::UtcNow.AddSeconds(50)
while (!(Test-Path "$local/dll-ok.txt") -and !(Test-Path "$local/failure.txt") -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 400}
if(Test-Path "$local/routes-ok.txt"){Get-Content "$local/routes-ok.txt"}
if(Test-Path "$local/failure.txt"){throw (Get-Content -Raw "$local/failure.txt")}
if(!(Test-Path "$local/dll-ok.txt")){throw 'Native probe timed out'}
Get-Content "$local/dll-ok.txt"
