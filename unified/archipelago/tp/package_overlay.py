"""Assemble the verified Windows host and AP module with the author's pinned resources."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

RESOURCE_SHA = 'b2f264c071f4f1cbeb5f212724feee53b8cc6302d633f88ce97fcbf8ab68a229'
METADATA_SHA = 'fc0d393cebfe8cf5c43b336f3c97133b7293542f7143946290ced491aaf35cd3'


def assemble(results, source, output):
    subprocess.run([sys.executable, str(Path(__file__).with_name('verify_link.py')), str(results)], check=True)
    template = (source / 'mod.json.in').read_bytes()
    if hashlib.sha256(template).hexdigest() != METADATA_SHA:
        raise ValueError('Unexpected Dusklight Archipelago mod metadata')
    metadata = template.replace(b'@ARCHIPELAGO_VERSION@', b'1.9.0')
    if json.loads(metadata)['id'] != 'com.noahsmaximum.dusklight_archipelago':
        raise ValueError('Unexpected Dusklight Archipelago mod ID')
    resources = {}
    digest = hashlib.sha256()
    for path in sorted((source / 'res').rglob('*')):
        if path.is_symlink():
            raise ValueError(f'Unexpected resource symlink: {path}')
        if path.is_file():
            name = path.relative_to(source).as_posix()
            data = path.read_bytes()
            digest.update(name.encode() + b'\0' + hashlib.sha256(data).digest())
            resources['mods/archipelago/' + name] = data
    if digest.hexdigest() != RESOURCE_SHA:
        raise ValueError('Resource set differs from the pinned mod source')
    files = {name: (results / name).read_bytes() for name in
             ('TwilightPrincessRandomizer.exe', 'tp_archipelago_core.dll')}
    files['mods/archipelago/mod.json'] = metadata
    files.update(resources)
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        with ZipFile(tmp_path, 'w') as archive:
            for name, data in sorted(files.items()):
                entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
        os.replace(tmp_path, output)
    finally:
        tmp_path.unlink(missing_ok=True)
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path, help='Directory with the verified pair from the Windows build')
    parser.add_argument('source', type=Path, help='Upstream mod checkout at 52facc0c0a354063dd3b4ec5d5d763ea8e65ea92')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    assemble(args.results, args.source, args.output)
