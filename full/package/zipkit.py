from pathlib import Path
import zipfile,hashlib
folder=Path('output')
paths=[folder/'CourageReborn_0.3.7.1_x64.msix',folder/'Microsoft.VCLibs.x64.14.00.appx',Path('full/package/Install.txt')]
kit=folder/'CourageReborn-0.3.7.1-Xbox.zip'
with zipfile.ZipFile(kit,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in paths:z.write(p,p.name)
    z.writestr('SHA256.txt',''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in paths))
with zipfile.ZipFile(kit) as z:
    if not all(z.read(p.name)==p.read_bytes() for p in paths):raise RuntimeError('ZIP mismatch')
print('Verified phone ZIP',kit.stat().st_size)
