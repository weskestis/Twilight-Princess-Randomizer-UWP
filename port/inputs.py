"""Keep mtimes only for byte-identical inputs on the same runner image and SDK.

Ninja checks command lines and input times. The source tree is freshly checked
out and patched on every build. No saves, disc images or signed files are cached.
"""
import hashlib,json,os,sys
from pathlib import Path
from subprocess import check_output
def compiler():
    return [os.environ.get(k,'') for k in ['VCToolsVersion','WindowsSDKVersion','ImageVersion']]+[check_output(['cmake','--version'],text=True).splitlines()[0]]
def snapshot(items):
    records={}
    skip={'.git','node_modules'}
    for base in ['cr','sdk','crgen','native','full']:
        for parent,dirs,files in os.walk(base):
            dirs[:]=[d for d in dirs if d not in skip]
            for name in files:
                path=Path(parent)/name
                if path.is_symlink() or path.stat().st_size>40000000: continue
                h=hashlib.sha256(path.read_bytes()).hexdigest()
                old=items.get(str(path))
                if old and old[0]==h:
                    os.utime(path,ns=(path.stat().st_atime_ns,old[1]))
                records[str(path)]=[h,path.stat().st_mtime_ns]
    return records
dest=Path('inputs.json')
cfg=compiler()
old={}
if dest.exists():
    previous=json.loads(dest.read_text())
    if cfg==previous['env']:
        old=previous['files']
    else:
        import shutil
        if Path('b').is_dir():shutil.move('b','old-build')
data=snapshot(old)
dest.write_text(json.dumps({'env':cfg,'files':data}))
print('Source files checked',len(data),'unchanged',sum(1 for k,v in data.items() if v==old.get(k)))
