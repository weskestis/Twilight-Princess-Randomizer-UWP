"""Check the retail-name dependency and every AP native game export."""
import pathlib
import sys
import pefile

p = pathlib.Path(sys.argv[1])
host = pefile.PE(str(p/'TwilightPrincessRandomizer.exe'))
mod = pefile.PE(str(p/'tp_archipelago_core.dll'))
for pe in (host, mod):
    assert pe.FILE_HEADER.Machine == 0x8664 and pe.OPTIONAL_HEADER.DllCharacteristics & 0x1000
imports = next(d for d in mod.DIRECTORY_ENTRY_IMPORT if d.dll.lower() == b'twilightprincessrandomizer.exe')
exports = {s.name for s in host.DIRECTORY_ENTRY_EXPORT.symbols}
missing = {i.name for i in imports.imports} - exports
if missing:
    raise RuntimeError(f'{len(missing)} game imports missing: {sorted(missing)[:10]}')
print(f'Both files target x64 AppContainer. All {len(imports.imports)} AP module game imports are present in the rebuilt host.')
