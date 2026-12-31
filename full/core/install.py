import subprocess,sys
for step in ["full/tracker/install.py","full/stages/install.py","full/quests/install.py","full/npc/install.py","full/core/awards.py","full/core/start.py","full/core/cards.py","full/flow/install.py","full/core/options.py"]:subprocess.run([sys.executable,step],check=True)
subprocess.run([sys.executable,'full/core/wire.py'],check=True)
from pathlib import Path
with Path('cr/pc/CMakeLists.txt').open('a') as f:f.write('\ninclude("D:/cx/full/core/game.cmake")\n')
