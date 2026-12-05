"""Emit the exact game IAT RVAs to verify after the real Windows loader relocates the DLL."""
import json
from pathlib import Path
import sys
import pefile

pe=pefile.PE(sys.argv[1],fast_load=True)
pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
game=next(x for x in pe.DIRECTORY_ENTRY_IMPORT if x.dll.lower()==b"twilightprincessrandomizer.exe")
entries=[dict(name=i.name.decode("ascii"),rva=i.address-pe.OPTIONAL_HEADER.ImageBase) for i in game.imports]
Path(sys.argv[2]).write_text(json.dumps(entries),encoding="utf-8")
