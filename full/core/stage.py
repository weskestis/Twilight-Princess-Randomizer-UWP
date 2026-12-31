from pathlib import Path
import sys,re,shutil,subprocess
sys.path.insert(0,"native/live")
import fetch
base=Path.cwd()
fetch.REPOS["TwilitRealm/dusklight-randomizer"][1].append("src")
fetch.REPOS["TwilitRealm/dusklight"][1].extend(["src/d","src/f_op","src/dusk/mods"])
for key,(_,paths) in fetch.REPOS.items():
    if key!='TwilitRealm/dusklight-randomizer':
        paths.append("LICENSE.md" if key=="TwilitRealm/dusklight" else "LICENSE")
embed=fetch.embeds
fetch.embeds=lambda root,sources:embed(root,[*sources,root/'dusklight-randomizer/src/randomizer_context.cpp'])
fetch.main()
g=Path("crgen")
r=g/"dusklight-randomizer"
src=r/"src"
sdk=g/"dusklight/sdk/include/mods"
def edit(path,old,new):
    s=path.read_text(encoding="utf-8")
    if s.count(old)!=1: raise RuntimeError(f'{path}: {old!r} occurs {s.count(old)} times')
    path.write_text(s.replace(old,new),encoding="utf-8")
p=r/"generator/seedgen/config.cpp"
a="auto settingsTree = LoadYAML(settingsPath);"
edit(p,a,a+'\n        this->_isGeneratingSpoilerLog = settingsTree[GENERATE_SPOILER_LOG].as<bool>(true);')
# Compile handlers directly into the host. No DLL loading and no mod ABI calls.
(src/"session.hpp").write_text('''#pragma once
#include <mods/svc/item.h>
#include <mods/svc/hook.h>
#include <fmt/format.h>
#include <cstdio>
namespace mods::log {
template<class... T> void error(fmt::format_string<T...> f,T&&...v){fmt::print(stderr,f,std::forward<T>(v)...);}
template<class... T> void debug(fmt::format_string<T...> f,T&&...v){error(f,std::forward<T>(v)...);}
template<class... T> void warn(fmt::format_string<T...> f,T&&...v){error(f,std::forward<T>(v)...);}
}
bool cr_active();
int cr_named(const char*, unsigned char, unsigned char*);
void cr_doc(bool,unsigned char&);
namespace randomizer::session { void setupRandomizerFile(); void update(); }
''')
p=src/"session.cpp"
s=p.read_text()
s=s[:s.index('ServiceManager svc_mng;')]+s[s.index('struct DerivedKey'):s.index('bool activateSeed(')]+s[s.index('void setupRandomizerFile()'):s.index('void registerStageEdits()')]+s[s.index('void update() {'):]
p.write_text(s)
p=src/'hooks.cpp'
shutil.copyfile(p,src/'hooks-original.inc')
s=p.read_text()
s=s[:s.index('DEFINE_HOOK(')]+('namespace randomizer::hooks {\nnamespace {\n')+s[s.index('std::string prevStage{};'):s.index('ModResult initialize()')]+ '}\n'
s=s[:s.index('    ResourceBuffer bti')]+'}\n\n'+s[s.index('HookAction hookPreShopSeqDecideYes'):]
s=s.replace('session::svc_mng.item->resolve_check(session::svc_mng.mod_ctx, checkName.c_str(),','cr_named(checkName.c_str(),').replace('execItemGet(i_this->m_itemNo, i_this->mItemGiveTag, i_this)','execItemGet(i_this->m_itemNo)')
s=s.replace('i_this->mItemGiveOriginalNo = itemId;', '').replace('i_this->mGoldenWolfItem = true;', 'cr_wolf = i_this;').replace('!i_this->mGoldenWolfItem','i_this != cr_wolf').replace('std::string prevStage{};', 'daObjLife_c* cr_wolf{};\nstd::string prevStage{};')
h=(sdk/'svc/hook.hpp').read_text()
s=s.replace('#include <mods/svc/hook.hpp>',h[h.index('namespace mods {'):h.index('/*\n * Trampoline')]+'}\n')
p.write_text(s)
p=src/'tools.cpp'
s=p.read_text()
s=s[:s.index('void saveAncientDocumentNum()')]+'void saveAncientDocumentNum(){cr_doc(true,g_skyCharacters);}\nvoid loadAncientDocumentNum(){cr_doc(false,g_skyCharacters);}\n'+s[s.index('u8 getAncientDocumentNum()'):]
p.write_text(s)
p=src/'randomizer_context.cpp'
s=p.read_text()
s=s[:s.index('    UiToastDesc desc')]+'    return std::nullopt;\n}\n\n'+s[s.index('std::filesystem::path RandomizerContext::GetSeedDataPath'):]
s=s[:s.index('static void DeleteFailedGenerationFiles(')]
p.write_text(s)
for name in ['hooks','session','randomizer_context','tools']:
    p=src/(name+'.cpp')
    s=re.sub(r'^#include [<"](?:mods/svc/log.hpp|ui/[^"]+|messages.hpp)[>"]','',p.read_text(),flags=re.M)
    p.write_text(s)
# Only the adaptation units need access to fields exposed in Dusklight's SDK.
# Mirror selected declarations. No field additions, layout or allocation changes.
for name in ['d/d_save','d/d_stage','Z2AudioLib/Z2SceneMgr','d/actor/d_a_door_shutter','d/actor/d_a_npc_fairy','d/actor/d_a_npc_ykm','d/actor/d_a_npc_zrz','d/actor/d_a_tbox2','d/actor/d_a_npc_zrc','d/d_menu_ring','d/actor/d_a_obj_life_container','d/actor/d_a_alink','d/d_meter2_draw','d/actor/d_a_itembase']:
    path=Path('cr/include')/(name+'.h')
    if not path.exists():
        print('Check header',path)
        continue
    dest=g/'access'/(name+'.h')
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_bytes(re.sub(rb'\b(?:private|protected)\s*:',b'public:',path.read_bytes()))
p=src/'hooks.cpp'
s=p.read_text().replace('getDisplayItemNo()','m_itemNo').replace('field_0x27f4','mPriActorOwn').replace('SAFE_STRCPY(stageName,','strcpy_s(stageName,').replace('i_staffId, "prm"', 'i_staffId, const_cast<char*>("prm")').replace('i_this->mItemOverridden','cr_is_replaced(i_this)').replace('i_this->mOverrideHover =','bool wantsHover =')
p.write_text('extern bool cr_is_replaced(const void*);\n'+s)
p=src/'randomizer_context.cpp'
edit(p,'getButtonZAlpha()','mButtonZAlpha')
edit(p,'->onEnable();','->enabled = 1;')
edit(src/'tools.cpp','MESSAGE_LANGUAGE_JAPANESE','randomizer::Text::JAPANESE')
p=src/'hooks.cpp'
s=p.read_text().replace('const u16 key = static_cast<u32>((getStageID() << 16)','const u32 key = static_cast<u32>((getStageID() << 16)')
s+='\nbool cr_wolf_actor(const void* p){return randomizer::hooks::cr_wolf == p;}\n'
s+='''
// Called only after the previous game's actors and UI have been destroyed.
// The process survives a return to file selection, unlike the old launcher.
void cr_reset_hooks() {
    using namespace randomizer::hooks;
    cr_wolf = nullptr;
    prevStage.clear();
    prevRoom = 0;
    isInZ2SceneMgrSetSceneName = false;
    g_InNpcBouSWait = false;
    hookLureHeart_isSkipGetItem = false;
    hookProcCoWarpInit_prevSlot18 = dItemNo_NONE_e;
    hookProcCoWarpInit_restoreSlot18 = false;
    monkeyData = {};
    leaderMode = 0;
    hookNpcShadWaitType1_patchItemNo = dItemNo_NONE_e;
    hookNpcShadWaitType1_isPatchItemNo = false;
    hookYeliaTakeWoodStatue_isOffWarashibeItem = false;
    hookEMdCreate_skipActor = nullptr;
    hookEMdCreate_prevSkipInfo = 0;
    hookGameoverCreate_prevSlot18 = dItemNo_NONE_e;
    hookGameoverCreate_restoreSlot18 = false;
    hookUkiCatch_isSkipSetBottle = false;
    shouldDisplayMenu = false;
    itemWheelDunText = itemWheelKeyText = nullptr;
    itemWheelTextFont = nullptr;
    gmKeyIcon.picture = bedKeyIcon.picture = bigKeyIcon.picture = nullptr;
    dungeonMapIcon.picture = compassIcon.picture = nullptr;
    pumpkinIcon.picture = cheeseIcon.picture = nullptr;
}
'''
p.write_text(s)
edit(src/'hooks.cpp','if (!i_this->mIsPrmsInit) {','if (!i_this->mIsPrmsInit) {\n        if(i_this==cr_wolf) cr_wolf=nullptr;')

subprocess.run([sys.executable,"full/core/regions.py"],check=True)
subprocess.run([sys.executable,'full/settings/worldfix.py',str(r/'generator')],check=True)
# Recompute the staged hashes after applying the portability changes.
manifest=g/'sha256.txt'
import hashlib
manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(g).as_posix()+'\n' for p in sorted(g.rglob('*')) if p.is_file() and p!=manifest))
