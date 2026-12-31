"""Port the official quest NPC reward checks to CR's present-demo item calls."""
from pathlib import Path
import re, sys

# Protect order-sensitive calls (Impaz supplies two distinct quest items and
# Auru has both dialogue and cutscene routes). Leave unrelated event calls alone.
ACTORS = {
    'ashB': [None, 'ashei_sketch'],
    'rafrel': ['auru_memo', 'auru_memo'],
    'zrc': ['coral_earring'],
    'impal': [None, 'ilia_charm', 'skybook'],
    'len': ['renado_letter'],
    'the': ['telma_invoice'],
    'uri': ['uli_cradle_reward'],
    'grs': ['key_shard_1:D_MN04'],
    'gro': ['key_shard_2:D_MN04'],
    'grr': ['key_shard_3:D_MN04'],
    'fairy': ['fairy_reward:D_SB01'],
    'ykw': ['snowboard_race_reward','dungeon_map:D_MN11'],
    'zrz': ['zora_armor'],
    'maro': ['archery_reward:F_SP109'],
    'aru': ['goats_reward'],
}
IZA = {'dItemNo_BOMB_IN_BAG_e':'iza_reward_1','dItemNo_BOMB_BAG_LV2_e':'iza_reward_2'}
CALL = re.compile(r'fopAcM_createItemForPresentDemo\(\s*&current\.pos,\s*([\w\[\]]+),([^;]*)\);')
GIVE = re.compile(r'DUSK_GIVE_TAG\("([^"]+)"\)')
DECL = 'extern unsigned char cr_gift(const char*, unsigned char);\nextern bool cr_active();\n'

def patch(cr=Path('cr'), dl=Path('crgen/dusklight')):
    files={}
    unique=set()
    for actor in [*ACTORS,'zra']:
        sub = Path('src/d/actor')/('d_a_npc_'+actor+('.inc' if actor=='zra' else '.cpp'))
        source=(dl/sub).read_text(encoding='utf-8',errors='surrogateescape')
        file=cr/sub
        text=file.read_text(encoding='utf-8',errors='surrogateescape')
        orig=list(CALL.finditer(source))
        dest=list(CALL.finditer(text))
        if not dest or [x[1] for x in orig]!=[x[1] for x in dest]:
            raise ValueError(f'{sub} present-demo sites differ from the official version')
        if actor=='zra':
            if len(dest)!=1 or dest[0][1]!='item_id':
                raise ValueError('Unexpected Iza reward dispatch')
            expression='item_id'
            for kind,name in IZA.items():
                if not re.search(r'item_id == '+kind+r'\)\s*\{\s*itemCheckName = "'+name+r'"',source):
                    raise ValueError(f'Missing official branch for {name}')
                expression=f'(item_id == {kind} ? cr_gift("{name}", item_id) : {expression})'
                unique.add(name)
            edits=[(dest[0],expression)]
        else:
            tags=[m[1] if (m:=GIVE.search(row[2])) else None for row in orig]
            if tags!=ACTORS[actor]:
                raise ValueError(f'{sub} unexpected reward routes {tags}')
            edits=[]
            for row, name in zip(dest,tags):
                if not name: continue
                if f'DUSK_ITEM_CHECK("{name}", {row[1]}, this)' not in source:
                    raise ValueError(f'{sub} upstream commit differs for {name}')
                edits.append((row,f'cr_gift("{name}", {row[1]})'))
                unique.add(name)
        for row,expression in reversed(edits):
            text=text[:row.start(1)]+f'(cr_active() ? {expression} : {row[1]})'+text[row.end(1):]
        files[file]=DECL+text
    if len(unique)!=19 or len(files)!=16:
        raise ValueError('Expected all 19 official quest routes')
    for path,text in files.items():
        path.write_bytes(text.encode('utf-8','surrogateescape'))
    print('Ported 19 quest checks in 16 actor files including three Goron Mines shards.')
    return unique

if __name__=='__main__':patch(*map(Path,sys.argv[1:]))
