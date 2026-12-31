$ErrorActionPreference='Stop'
$root = (Get-Location).Path
$assets = New-Item -ItemType Directory -Force -Path "$root/layout/Assets"
New-Item -ItemType Directory -Force -Path "$root/output" | Out-Null
Copy-Item port/AppxManifest.xml layout
Copy-Item b/CourageReborn.exe layout
Copy-Item sdk/bin/SDL3.dll layout
Copy-Item sdl/LICENSE.txt layout/SDL3-LICENSE.txt
Copy-Item cr/LICENSE.md layout/Courage-Reborn-LICENSE.md
# Use the project's own app mark and keep its aspect ratio intact.
Add-Type -AssemblyName System.Drawing
$mark = [System.Drawing.Image]::FromFile("$root/cr/pc/assets/WolfSymbol.png")
try {
    foreach ($entry in @(@("Icon",44,44),@("Store",50,50),@("Tile",150,150),@("Splash",620,300))) {
        $name,$w,$h = $entry
        $canvas = [Drawing.Bitmap]::new($w,$h)
        $graphics = [Drawing.Graphics]::FromImage($canvas)
        $graphics.Clear([Drawing.Color]::FromArgb(16,29,35))
        $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $scale = [Math]::Min($w/$mark.Width,$h/$mark.Height) * 0.83
        $dw=[int]($mark.Width*$scale)
        $dh=[int]($mark.Height*$scale)
        $graphics.DrawImage($mark, [int](($w-$dw)/2), [int](($h-$dh)/2), $dw, $dh)
        $canvas.Save((Join-Path $assets.FullName "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
        $graphics.Dispose()
        $canvas.Dispose()
    }
} finally { $mark.Dispose() }
$notices=New-Item -ItemType Directory -Force -Path "$root/layout/Notices"
foreach ($component in @("rainfall","rainfall/external/xxhash","siphon","gcesfa","gcesfa/external/esfa","miniaudio")) {
    $dir="cr/pc/external/$component"
    Get-ChildItem $dir -File | Where-Object Name -Match '^(LICENSE|NOTICE|COPYING)(\.|$)' | ForEach-Object {
        Copy-Item $_.FullName (Join-Path $notices.FullName ($component.Replace('/','-')+'-'+$_.Name))
    }
}
Get-ChildItem deps -Directory | ForEach-Object {
    $dep=$_.Name
    Get-ChildItem $_.FullName -Directory | ForEach-Object {
        Get-ChildItem $_.FullName -File | Where-Object Name -Match '^(LICENSE|NOTICE|COPYING)(\.|$)' | ForEach-Object {
            Copy-Item $_.FullName (Join-Path $notices.FullName ($dep+'-'+$_.Name))
        }
    }
}
