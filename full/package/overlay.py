"""Stage only the compiled UI, menu theme, notices and 12 shader blobs."""
from itertools import product
from pathlib import Path
import json
import shutil

PREFIX="ui/default/"
FILES = {PREFIX + name for name in (
    'app.bundle.js', 'theme.json', 'fonts/CinzelDecorative-Black.ttf',
    'fonts/Default-Regular.ttf', 'fonts/GameCube.ttf', 'fonts/GeistMono-Regular.ttf',
    'fonts/Inter-Bold.ttf','fonts/Inter-Medium.ttf','fonts/OFL.txt',
    'fonts/Raleway-Variable.ttf','images/crest-left.png','images/crest-right.png',
    'images/wolf.png','sfx/click.ogg','sfx/hover.ogg','sfx/startGame.ogg')}
SHADERS = {'ui/shaders/'+name+'.'+stage+'.dxbc' for name, stage in product(
    ('blit','blur','box','effect','image','text'),('vert','frag'))}
def check_overlay(read):
    for name in sorted(FILES|SHADERS):
        data = read(name)
        if not data or (name in SHADERS and data[:4]!=b'DXBC'):
            raise RuntimeError('Invalid menu resource '+name)
    if json.loads(read(PREFIX+'theme.json'))['audio']['tracks']:
        raise RuntimeError('Unexpected music track')
    bundle=read(PREFIX+'app.bundle.js')
    for phrase in [b'System Settings',b'Map Loader',b'Freecam',b'Screenshots']:
        if phrase not in bundle:
            raise RuntimeError('Missing menu entry '+str(phrase))
    print('Courage Reborn UI checked',len(bundle),'bytes and',len(SHADERS),'DXBC shaders')

if __name__=='__main__':
    for path in sorted(Path('b/ui').rglob('*')):
        if path.is_file():
            print(path.as_posix(),path.stat().st_size)
    check_overlay(lambda name: Path("b",name).read_bytes())
    for name in FILES|SHADERS:
        dest=Path("layout",name)
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(Path("b",name),dest)
    native=Path("cr/pc/external/creact")
    for rel,name in [('LICENSE','Creact-LICENSE.txt'),('THIRD-PARTY-NOTICES.md','Creact-NOTICES.md'),
                     ('quickjs/LICENSE','QuickJS-LICENSE.txt')]:
        shutil.copyfile(native/rel,Path('layout/Notices',name))
    for dep in ('react','react-reconciler','scheduler','@getcreact/creact'):
        root=Path('cr/pc/ui/node_modules',dep)
        for file in root.glob('LICENSE*'):
            if file.is_file():
                shutil.copyfile(file,Path('layout/Notices',dep.replace('/','-')+'-'+file.name))
