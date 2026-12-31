from pathlib import Path
import subprocess,re
# The GitHub ZIP can have older timestamps than the cache. Regenerate each
# host adapter and in-game handler before using the main game object cache.
for obj in Path('b/CMakeFiles').rglob('*.obj'):
    name=obj.as_posix().lower()
    if (obj.name in {"d_file_sel_info.cpp.obj","card.cpp.obj","m_Do_MemCard.cpp.obj","game.cpp.obj","overlay.cpp.obj",
                     "d_save.cpp.obj","d_com_inf_game.cpp.obj","d_file_select.cpp.obj",
                     "d_item.cpp.obj","d_a_e_hp.cpp.obj","d_a_obj_item.cpp.obj",
                     "d_a_obj_shield.cpp.obj","d_shop_system.cpp.obj","d_menu_save.cpp.obj",
                     "d_msg_flow.cpp.obj","d_msg_object.cpp.obj","main_pc.cpp.obj",
                     "d_stage.cpp.obj","d_s_play.cpp.obj","d_a_e_po.cpp.obj","renderer_sdl.cpp.obj"} or
        '/full/' in name or '/crgen/dusklight-randomizer/src/' in name or
        '/crgen/dusklight-randomizer/generator/' in name and obj.name in
        ('text.cpp.obj','hints.cpp.obj','dungeon.cpp.obj','world.cpp.obj','config.cpp.obj','entrance_shuffle.cpp.obj')):
        print('Recompile',obj.name,flush=True)
        obj.unlink()

p=subprocess.Popen(['ninja','-C','b','-k','0','-j','4','courage'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
seen=set()
with open('build-report.txt','w',encoding='utf8') as report:
 for line in p.stdout:
    report.write(line)
    if re.match(r'^\[\d*00/',line) or re.search(r'FAILED:|^error|^fatal|^bun |^vite |^creact:|^CMake Error|^TypeError|^SyntaxError|^\[.*\] Linking',line,re.I): print(line[:144],flush=True)
    if re.search(r'error [A-Z]|: error:|ninja:|unresolved external|LNK\d+:',line,re.I):
        msg=re.sub(r'(^.*[\\/])([^\\/]+\(\d+.*error [A-Z])',r'\2',line)
        if msg not in seen and len(seen)<320: print(msg.rstrip()[:340],flush=True)
        seen.add(msg)
exit(p.wait())
