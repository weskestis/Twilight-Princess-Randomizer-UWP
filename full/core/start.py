"""Route all game creation and continuation through the in-game quest logs."""
from pathlib import Path

def edit(path,a,b):
    p=Path("cr")/path
    s=p.read_text(encoding="utf8")
    if s.count(a)!=1:raise ValueError(f'{path}: {a!r} found {s.count(a)} times')
    p.write_text(s.replace(a,b),encoding="utf8",newline="\n")

main='pc/src/main_pc.cpp'
edit(main,'                tp_tick();','                tp_tick();\n                cr_update();')
decl='#include "cr/core/frames/vdt.hpp"'
edit(main,decl,decl+'\nextern void cr_update();\nextern void cr_settings_shutdown();')
edit(main,'    run(argc, argv, platform);','''    struct DrainSeedWorker {
        ~DrainSeedWorker() { cr_settings_shutdown(); }
    } drainSeedWorker;
    run(argc, argv, platform);''')
select='src/d/d_file_select.cpp'
a='void dFile_select_c::_create() {'
edit(select,a,'''extern bool cr_gate_begin(int,bool,const unsigned char*,bool);
extern int cr_gate_consume(int,bool);
extern void cr_gate_reset();
extern bool cr_legacy_card();
extern const char* cr_card_file();
extern const char* cr_default_card();
#include <cstddef>
#include <cstring>

void dFile_select_c::_create() {
    cr_gate_reset();''')
a='void dFile_select_c::dataSelect() {'
edit(select,a,a+'''
    if (!cr::menu::main_menu::isOpen() && mSelectNum < 3) {
        const int answer = cr_gate_consume(mSelectNum,false);
        if (answer == 2) {
            // Only an idle selector can reach this point. Invalidate every
            // visible row before letting the native card check run again.
            mSelIcon->setAlphaRate(0.0f);
            for(int i=0;i<3;++i) {
                field_0x00e0[i]=0;
                mIsNoData[i]=mIsDataNew[i]=false;
                mFileInfoDatBasePane[i]->setAlpha(0);
                mFileInfoNoDatBasePane[i]->setAlpha(0);
                mSelFilePane_Book_l[i]->setAlpha(0);
                mSelFileMoyoPane[i]->setAlpha(0);
                mSelFileGoldPane[i]->setAlpha(0);
                mSelFileGold2Pane[i]->setAlpha(0);
            }
            std::memset(mSaveData,0,sizeof(mSaveData));
            mSelectNum=mLastSelectNum=0;
            dComIfGs_setNoFile(0);
            displayInit();
            return;
        }
        if (answer < 0) return;
        if (answer == 1) {
            if (!mIsNoData[mSelectNum] && mIsDataNew[mSelectNum]) dataSelectStart();
            return;
        }
        if (mDoCPd_c::getTrigY(PAD_1) || mDoCPd_c::getTrigX(PAD_1)) {
            cr_gate_begin(mSelectNum,false,nullptr,true);
            return;
        }
    }''')
a='        dataSelectStart();  // run the quest log open process'
edit(select,a,'''        if (mSelectNum < 3 && !mIsNoData[mSelectNum] && mIsDataNew[mSelectNum] &&
            cr_gate_begin(mSelectNum,false,nullptr,false)) return;
'''+a)
# Intercept Start only after users have chosen a populated slot. Copy and
# erase remain available even when the matching seed profile is unavailable.
a='void dFile_select_c::menuSelect() {'
edit(select,a,a+'''
    const int answer=cr_gate_consume(mSelectNum,true);
    if (answer < 0) return;
    if (answer == 1) {
        if (mSelectMenuNum == 1) menuSelectStart();
        return;
    }''')
a='        menuSelectStart();\n    } '
edit(select,a,'''        if (mSelectMenuNum == 1 && mSelectNum < 3 &&
            cr_gate_begin(mSelectNum,true,mSaveData[mSelectNum]+offsetof(dSv_save_c,reserve),false)) return;
'''+a)
# Keep the existing 512-byte header and its animations, including after
# copy, erase, or a trip to the native main menu.
a='''    if (param_3 == 0) {
        mHeaderTxtPane[mHeaderTxtDispIdx]->alphaAnimeStart(0);'''
edit(select,a,'''    if (i_msgId == 0x43) {
        auto* title=static_cast<J2DTextBox*>(mHeaderTxtPane[dispIdx]->getPanePtr());
        title->setFontSize(19.0f,19.0f);
        const char* card=cr_card_file();
        std::strcpy(mHeaderStringPtr[dispIdx],cr_legacy_card() ? "Seed Files    Y: More Saves" :
            card && std::strcmp(card,cr_default_card()) ? "Save Card    Y: More Saves" : "Select File    Y: More Saves");
    }
'''+a)
save='src/d/d_save.cpp'
a='void dSv_save_c::init() {'
edit(save,a,"#include <cstring>\n"+a+'''
    // A new or erased file cannot inherit a previous game's seed marker.
    std::memset(&reserve,0,sizeof(reserve));''')
info='src/d/d_file_sel_info.cpp'
a='int dFile_info_c::setSaveData(dSv_save_c* i_savedata, BOOL i_validChksum, u8 i_dataNo) {'
edit(info,a,'extern bool cr_quest_label(const unsigned char*,char*);\n'+a)
a='''            setSaveDate(i_savedata);
            setPlayTime(i_savedata);'''
edit(info,a,a+'''
            auto* caption=static_cast<J2DTextBox*>(mFileInfo.Scr->search(MULTI_CHAR('f_s_t_02')));
            if (caption && caption->getStringPtr()) {
                if (cr_quest_label(reinterpret_cast<const unsigned char*>(&i_savedata->reserve),mSaveDate))
                    std::strcpy(caption->getStringPtr(),"Randomizer");
                else
                    dMeter2Info_getString(0x3D0,caption->getStringPtr(),NULL);
            }''')
a='''        if (!mDoAud_resetRecover()) {
            return false;
        }'''
edit('src/d/d_s_play.cpp',a,a+'''
        extern bool cr_active();
        extern void cr_unload();
        if(cr_active())cr_unload();''')
