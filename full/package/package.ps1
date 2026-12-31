$ErrorActionPreference='Stop'
$tools = Get-ChildItem "${env:ProgramFiles(x86)}/Windows Kits/10/bin" -Directory | Where-Object { $_.Name -match '^10\.0\.\d+\.0$' -and (Test-Path "$($_.FullName)/x64/makeappx.exe") } | Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
if (!$tools) {throw "Packaging SDK not found"}
$lib = Get-ChildItem "${env:ProgramFiles(x86)}/Microsoft SDKs/Windows Kits/10/ExtensionSDKs/Microsoft.VCLibs/14.0/Appx/Retail/x64" -Filter '*.appx' | Where-Object { $_.Name -notmatch 'UWPDesktop|Debug' } | Select-Object -First 1
if (!$lib) {throw "UWP VC Runtime not found"}
Copy-Item -LiteralPath $lib.FullName -Destination 'output/Microsoft.VCLibs.x64.14.00.appx'
$msix = 'output/CourageReborn_0.3.6.3_x64.msix'
& "$($tools.FullName)/x64/makeappx.exe" pack /nc /d layout /p $msix /o
if ($LASTEXITCODE) {throw "MakeAppx failed"}
$devCert=New-SelfSignedCertificate -Type Custom -Subject 'CN=WesKestis' -KeyUsage DigitalSignature -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 -CertStoreLocation 'Cert:\CurrentUser\My' -NotAfter (Get-Date).AddYears(2) -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3','2.5.29.19={text}')
try {
    & "$($tools.FullName)/x64/signtool.exe" sign /fd SHA256 /s My /sha1 $devCert.Thumbprint $msix
    if ($LASTEXITCODE) {throw "Signing failed"}
    $certBytes = [Convert]::ToBase64String($devCert.RawData)
    $env:EXPECTED_SIGNER = $certBytes
} finally {
    Remove-Item "Cert:\CurrentUser\My\$($devCert.Thumbprint)" -DeleteKey
}
python full/package/verify.py
if ($LASTEXITCODE) {throw "Package validation failed"}
