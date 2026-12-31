$ErrorActionPreference='Stop'
& ./port/layout.ps1
$manifest=Get-Content port/AppxManifest.xml -Raw
$manifest=$manifest.Replace('0.1.0.0','0.3.7.0').Replace('Courage Reborn for Xbox Dev Mode','Courage Reborn with the Dusklight Randomizer mod')
Set-Content layout/AppxManifest.xml -Value $manifest -Encoding utf8
Copy-Item crgen/revisions.txt layout/Notices/Generator-NOTICE.txt
$imports=dumpbin /imports b/CourageReborn.exe | Out-String
if ($imports -match '(?im)^\s*(?:MSVCP140|VCRUNTIME140|VCRUNTIME140_1|PSAPI|Dusklight2UWP)\.(?:dll|exe)\s*$') {throw 'Unexpected external runtime'}
if ($imports -notmatch '(?i)SDL3.dll' -or $imports -notmatch '(?i)VCRUNTIME140_APP.dll') {throw 'Missing Store runtime dependency'}

Get-ChildItem -Path crgen -Directory | ForEach-Object {
    $component=$_.Name
    Get-ChildItem -Path $_.FullName -File | Where-Object Name -Match '^LICENSE(\.|$)' | ForEach-Object {
        Copy-Item $_.FullName (Join-Path 'layout/Notices' ("Generator-"+$component+'-'+$_.Name))
    }
}
python full/package/overlay.py
if ($LASTEXITCODE) {throw 'Could not stage the native menu and shaders'}
