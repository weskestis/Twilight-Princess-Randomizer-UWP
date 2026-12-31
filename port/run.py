"""Keep Actions output readable. Preserve full compiler diagnostics in the log."""
import re,sys,subprocess
build,*targets=sys.argv[1:]
p=subprocess.Popen(['ninja','-C',build,'-k','18','-j','4',*targets],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
seen=set()
with open(build+'-build.log','w',encoding='utf-8') as log:
 for line in p.stdout:
    log.write(line)
    if re.match(r'^\[\d*00/',line) or ('Linking' in line and 'executable' in line):
        print(line.strip()[:260],flush=True)
    if re.search(r'error |FAILED:|ninja:|unresolved external|: fatal |LNK[0-9]+:',line,re.I):
        if line not in seen and len(seen)<110: print(line.rstrip()[:630],flush=True)
        seen.add(line)
sys.exit(p.wait())
