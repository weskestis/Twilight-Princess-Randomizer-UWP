from pathlib import Path
import subprocess,sys
root=Path('crgen/dusklight-randomizer/src')
subprocess.run([sys.executable,'full/hooks/bind.py','cr',str(root/'hooks-original.inc'),str(root/'dispatch.inc')],check=True)
with (root/'hooks.cpp').open('a') as f:f.write('\n#include "dispatch.inc"\n')
