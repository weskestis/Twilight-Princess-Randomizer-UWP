"""Compare the AP imports with the actual x64 COFF archives before the final host link."""
from pathlib import Path
import struct
import sys
import pefile


def symbols(path):
    # The first COFF linker member maps symbols to archive members. The object
    # bulk can be large, but only the symbol directory needs to be read.
    with path.open('rb') as f:
        if f.read(8) != b'!<arch>\n':
            return set()
        head = f.read(60)
        if head[:16].rstrip() != b'/' or head[58:60] != b'`\n':
            return set()
        size = int(head[48:58])
        data = f.read(size)
    count = struct.unpack_from('>I', data)[0]
    return set(data[4+4*count:].rstrip(b'\0').split(b'\0'))


module = pefile.PE(sys.argv[1], fast_load=True)
module.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
host = next(d for d in module.DIRECTORY_ENTRY_IMPORT if d.dll.lower() == b'twilightprincessrandomizer.exe')
requested = {i.name for i in host.imports}
providers = {}
near = set()
for root in map(Path, sys.argv[2:]):
    for path in root.rglob('*.lib'):
        ids = symbols(path)
        found = ids & requested
        if found:
            print(f'{path}: {len(found)} exact host symbols')
            for name in found:
                providers.setdefault(name, path)
        near.update(n for n in ids if n.startswith((b'?GX', b'?C_MTX', b'?C_VEC', b'?PSVEC')))
missing = sorted(requested - providers.keys())
if missing:
    print(f'{len(missing)} requested symbols were not found in these static libraries')
    for name in missing:
        alternatives = sorted(n for n in near if n.startswith(b'?' + name + b'@@'))
        print(name.decode(), [n.decode() for n in alternatives[:2]])
else:
    print(f'All {len(requested)} native imports were found in the compiled x64 static libraries')
