from pathlib import Path
import base64,os,struct,sys,xml.etree.ElementTree as ET,zipfile
from hashlib import sha256
def check(test,reason):
    if not test: raise RuntimeError(reason)
def header(data):
    check(data[:2]==b'MZ','Bad executable')
    pe=struct.unpack_from('<I',data,60)[0]
    check(data[pe:pe+6]==b'PE\0\0\x64\x86','Expected an x64 PE image')
    check(struct.unpack_from('<H',data,pe+24)[0]==0x20b,'Expected PE32+')
    subsystem,flags=struct.unpack_from('<HH',data,pe+24+68)
    check(subsystem==2 and flags&0x1000,'Missing GUI AppContainer flags')
def package(file):
    with zipfile.ZipFile(file) as z:
        check('AppxSignature.p7x' in z.namelist(), 'Signature missing')
        doc=ET.fromstring(z.read('AppxManifest.xml'))
        item=doc.find('{*}Identity')
        check(item.get('ProcessorArchitecture')=='x64','Wrong architecture')
        return doc,item
if __name__=='__main__':
    output=Path('output')
    msix,=output.glob('*.msix')
    appx,=output.glob('*.appx')
    m,i=package(msix)
    check(i.get('Name')=='WesKestis.CourageReborn' and i.get('Publisher')=='CN=WesKestis','Wrong identity')
    d,=m.findall('.//{*}PackageDependency')
    _,lib=package(appx)
    check(lib.get('Name')==d.get('Name')=='Microsoft.VCLibs.140.00','Wrong VC runtime')
    check(lib.get('Publisher')==d.get('Publisher'),'Wrong VC publisher')
    version=lambda s:tuple(map(int,s.split('.')))
    check(version(lib.get('Version'))>=version(d.get('MinVersion')),'VC runtime too old')
    with zipfile.ZipFile(msix) as z:
        signature=z.read('AppxSignature.p7x')
        check(signature.startswith(b'PKCX') and base64.b64decode(os.environ['EXPECTED_SIGNER']) in signature,'Unexpected signing certificate')
        for file in ['CourageReborn.exe','SDL3.dll']:
            data=z.read(file)
            header(data)
            check(data==Path('layout',file).read_bytes(),'Stale binary in package')
        exe=z.read('CourageReborn.exe')
        for marker in (b"Randomizer save %u",b"Loaded %zu named rewards",b"Generate and play",b"Dusklight tracker ready",b"Prepared %zu flow nodes"):
            check(marker in exe,'Missing native module '+str(marker))
        check(b"Xbox title loop: restarting opening" in exe and b"Xbox HDMI at startup" in exe, "Stale title or host")
        check(b"CoreWindow rejected interval zero" in z.read('SDL3.dll'), "Stale SDL presentation code")
        for marker in (b"Quest log %d prepared seed",b"File selection remounted",b"Main quest logs",b"New save card"):
            check(marker in exe,"Missing quest log support "+str(marker))
        check("Randomizer mod".encode("utf-16le") not in exe,"Old startup chooser is still present")
        check(i.get("Version")=="0.3.7.0","Wrong update version")
        for forbidden in [b"QA generating world",b"QA tick",b"QA reached",b"QA PASS"]:
            check(forbidden not in exe, 'Instrumented build cannot ship')
        app,=m.findall(".//{*}Application")
        check(app.get('Executable')=='CourageReborn.exe' and app.get('Id')=='App','Wrong host application')
        check(z.read('Notices/Generator-NOTICE.txt').find(b'1f24e81303536db4b77f49d057a8ec1f11162000')>=0,'Generator source changed')
        print('Courage Reborn is the only executable. Randomizer is built in.')
        allowed={'CourageReborn.exe' ,'SDL3.dll','AppxManifest.xml','AppxSignature.p7x',
                 'AppxBlockMap.xml','[Content_Types].xml','SDL3-LICENSE.txt','Courage-Reborn-LICENSE.md',
                 'Assets/Tile.png','Assets/Store.png','Assets/Icon.png','Assets/Splash.png','AppxMetadata/CodeIntegrity.cat'}
        from overlay import FILES, SHADERS, check_overlay
        check_overlay(z.read)
        allowed.update(FILES|SHADERS)
        for name in z.namelist():
            check(name in allowed or name.startswith('Notices/') and '/' not in name[8:] and 'license' in name.lower() or
                  name.startswith('Notices/') and '/' not in name[8:] and ('notice' in name.lower() or 'copying' in name.lower()), 'Unexpected package file '+name)
        check(z.testzip() is None,'MSIX CRC failure')
        print('Package allowlist confirmed. No user disc or extracted game data included.')
    for p in (msix,appx):
        digest=sha256()
        with p.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
        print(p.name,p.stat().st_size,digest.hexdigest())

