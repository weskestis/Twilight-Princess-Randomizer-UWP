"""Courage Reborn 1.0.0 static bindings for the official item service."""
from pathlib import Path
import re
changes={}
def load(name):
    p=Path('cr/src/d')/(('actor/d_a_'+name if not name.startswith('d_') else name)+'.cpp')
    if name=='f_op_actor_mng':p=Path('cr/src/f_op/f_op_actor_mng.cpp')
    if p not in changes:changes[p]=p.read_text(encoding="utf-8",errors='surrogateescape')
    return p
def edit(name,anchor,insert):
    p=load(name)
    s=changes[p]
    if s.count(anchor)!=1:raise ValueError(f'{name}: {anchor!r} occurred {s.count(anchor)} times')
    changes[p]=s.replace(anchor,insert)
def after(name,anchor,insert):edit(name,anchor,anchor+'\n    '+insert)
def before(name,anchor,insert):edit(name,anchor,insert+'\n    '+anchor)

# File creation awards inventory before a stage exists. Dusklight uses the
# persistent stage bits alone if there is no live stage to mirror them into.
p=load('d_com_inf_game')
guard='if (i_stageNo == dStage_stagInfo_GetSaveTbl(dComIfGp_getStageStagInfo())) {'
if changes[p].count(guard)!=29:raise ValueError('Unexpected stage save accessors')
changes[p]=changes[p].replace(guard,guard.replace('if (','if (dComIfGp_getStageStagInfo() && '))
edit('d_item','int tmp = dStage_stagInfo_GetSaveTbl(stag_info);',
     'int tmp = stag_info ? dStage_stagInfo_GetSaveTbl(stag_info) : -1;')

# Only change the reward bytes. The engine keeps its own open/collect flags.
after('tbox','field_0x982 = home.angle.z;', '''    if(cr_active()) field_0x982 = static_cast<s16>((field_0x982 & 0xff) |
            (cr_pick(1,getTboxNo(),getItemNo()) << 8));''')
for name in ['tbox','tbox2']:
    flag='getTboxNo()' if name=='tbox' else 'fopAcM_GetParamBit(this, 16, 8)'
    edit(name,'u8 item_no = getItemNo();','u8 item_no = cr_pick(1,'+flag+',getItemNo());')
after('tbox2','fopAcM_ct(this, daTbox2_c);','''if(cr_active()) {
        u8 item=cr_pick(1,fopAcM_GetParamBit(this,16,8),getItemNo());
        fopAcM_SetParam(this,(fopAcM_GetParam(this)&0xffffff00u)|item);
    }''')
before('obj_item','field_0x95d = true;', '''if(cr_active()){
            auto params=fopAcM_GetParam(this);
            auto reward=cr_field(this,daItem_prm::getItemBitNo(this),params&255);
            fopAcM_SetParam(this,(params&0xffffff00u)|reward);
        }''')
# The Ordon Shield has a valid field model, but its original 0xff flags tell
# daItem to skip the entire field resource load. It can now spawn outdoors.
edit('obj_item','BOOL flag = dItem_data::chkFlag(m_itemNo, 2);',
     'BOOL flag = !cr_is_replaced(this) && dItem_data::chkFlag(m_itemNo, 2);')
# The boomerang's scripted pickup belongs to Ook's location. A boomerang
# randomized into any other location behaves like a normal pickup.
orig='cr_field_original(this,m_itemNo) == dItemNo_BOOMERANG_e'
edit('obj_item','''if (m_itemNo == dItemNo_BOOMERANG_e) {
        itemGetNextExecute();''','''if ('''+orig+''') {
        if (cr_active()) {
            setFlag(FLAG_INIT_GET_ITEM_e);
            procInitGetDemoEvent();
            fopAcM_onItem(this, mItemBitNo);
            mCcCyl.SetTgType(0);
            mCcCyl.OffCoSPrmBit(1);
            mCcCyl.ClrTgHit();
            mCcCyl.ClrCoHit();
        } else itemGetNextExecute();''')
edit('obj_item','if (m_itemNo == dItemNo_BOOMERANG_e) {','if ('+orig+') {')
edit('obj_item','type == TYPE_BOOM_HIT_e || m_itemNo == dItemNo_BOOMERANG_e','type == TYPE_BOOM_HIT_e || '+orig)
edit('obj_item','''    switch (m_itemNo) {
    case dItemNo_HEART_e:
        itemActionForHeart();''','''    if ('''+orig+''') {
        itemActionForBoomerang();
    } else switch (m_itemNo) {
    case dItemNo_HEART_e:
        itemActionForHeart();''')
edit('obj_item','''    case dItemNo_BOOMERANG_e:
        itemActionForBoomerang();
        break;
''','')
edit('obj_item','''            itemGet();
            if (!haveItem) {''','''            itemGet();
            if (!haveItem && (!cr_is_replaced(this) ||
                (m_itemNo >= dItemNo_GREEN_RUPEE_e && m_itemNo <= dItemNo_SILVER_RUPEE_e))) {''')
# If an item event times out, the game awards it directly instead. Provide
# the missing branch for progressive items and avoid arrow fall-through.
edit('obj_item','''        execItemGet(m_itemNo);
    default:''','''        execItemGet(m_itemNo);
        break;
    default:
        if (cr_is_replaced(this)) {
            mDoAud_seStart(Z2SE_CONSUMP_ITEM_GET, NULL, 0, 0);
            execItemGet(cr_field_commit(this,mItemBitNo,m_itemNo));
            break;
        }''')
for name,bit,deleter in [('obj_item','mItemBitNo','int daItem_c::_daItem_delete() {'),
                         ('obj_life_container','getSaveBitNo()','int daObjLife_c::_delete() {')]:
    after(name,deleter,'cr_field_forget(this);')
    a='fopAcM_createItemForTrBoxDemo(&current.pos, m_itemNo,'
    edit(name,a,a.replace('m_itemNo','cr_field_commit(this,'+bit+',m_itemNo)'))
before('obj_smallkey','mIsPrmInit = TRUE;', 'if(cr_active()) m_itemNo=cr_field(this,getSaveBitNo(),dItemNo_SMALL_KEY_e);')
edit('obj_smallkey','m_itemNo = dItemNo_SMALL_KEY_e;', 'if (!cr_active()) m_itemNo = dItemNo_SMALL_KEY_e;')
after('obj_smallkey','int daKey_c::_delete() {','cr_field_forget(this);')
edit('obj_smallkey','CheckFieldItemCreateHeap, 0x840','CheckFieldItemCreateHeap, cr_active()?0x4000:0x840')
edit('obj_smallkey','fopAcM_createItemForTrBoxDemo(&current.pos, m_itemNo,',
     'fopAcM_createItemForTrBoxDemo(&current.pos, cr_field_commit(this,getSaveBitNo(),m_itemNo),')
# CR's synchronous fastCreate cannot wait on a newly requested model. As in
# Dusklight, queue a replacement drop for asynchronous creation. Match the
# deferred velocity to its process ID so another pickup cannot consume it.
a='fpc_ProcID fopAcM_createItemForBoss(const cXyz* i_pos, int i_itemNo, int i_roomNo,'
edit('f_op_actor_mng',a,'''namespace {
struct CrDropMotion {
    fpc_ProcID id = fpcM_ERROR_PROCESS_ID_e;
    f32 forward = 0.0f;
    f32 vertical = 0.0f;
} cr_drop_motion;
}

bool cr_restore_drop_motion(unsigned id, float& forward, float& vertical) {
    if (cr_drop_motion.id == fpcM_ERROR_PROCESS_ID_e || cr_drop_motion.id != id)
        return false;
    forward = cr_drop_motion.forward;
    vertical = cr_drop_motion.vertical;
    cr_drop_motion.id = fpcM_ERROR_PROCESS_ID_e;
    return forward != 0.f || vertical != 0.f;
}

'''+a)
before('f_op_actor_mng','int _ = -1;', '''if (cr_active()) {
        const u8 original = i_itemNo & 255;
        if (original == dItemNo_UTAWA_HEART_e && param_8 == -1) param_8 = 0x9f;
        if (cr_pick(2,param_8,original) != original) {
            const u32 asyncParams = 0xffff0000u | ((param_8 & 255) << 8) | original;
            const fpc_ProcID id = fopAcM_create(fpcNm_Obj_LifeContainer_e, asyncParams,
                                                i_pos, i_roomNo, i_angle, i_scale, -1);
            if (id != fpcM_ERROR_PROCESS_ID_e) cr_drop_motion = {id, i_speedF, i_speedY};
            return id;
        }
    }''')
after('obj_life_container','mRotateSpeed = 7000;', '''if (cr_active() && !cr_restore_drop_motion(fopAcM_GetID(this),speedF,speed.y) &&
        cr_is_replaced(this)) {
        const auto original = cr_field_original(this,m_itemNo);
        if (original == dItemNo_UTAWA_HEART_e ||
            (original >= dItemNo_M_BEETLE_e && original <= dItemNo_F_MAYFLY_e)) {
            fopAcM_SetGravity(this,0.0f);
            mRotateSpeed = 550;
        }
    }''')
# Run once, before the first resource request. Boss drops use persistent
# item bit 0x9f even when the randomized reward does not set StageLife.
before('obj_life_container','mIsPrmsInit = true;', '''if(cr_active()) {
            cr_field_forget(this);
            if (!cr_wolf_actor(this)) {
                if (getItemNo()==dItemNo_UTAWA_HEART_e && getSaveBitNo()==0xff)
                    fopAcM_SetParam(this,(fopAcM_GetParam(this)&0xffff00ffu)|0x9f00u);
                auto reward=cr_field(this,getSaveBitNo(),getItemNo());
                fopAcM_SetParam(this,(fopAcM_GetParam(this)&0xffffff00u)|reward);
            }
        }''')
edit('obj_life_container','m_itemNo == dItemNo_UTAWA_HEART_e && dComIfGs_isStageLife()', 'm_itemNo == dItemNo_UTAWA_HEART_e && dComIfGs_isStageLife() && !cr_is_replaced(this) && !(cr_active() && cr_wolf_actor(this))')
edit('obj_life_container','if (m_itemNo != dItemNo_KAKERA_HEART_e && m_itemNo != dItemNo_UTAWA_HEART_e)', 'if (!cr_active() && m_itemNo != dItemNo_KAKERA_HEART_e && m_itemNo != dItemNo_UTAWA_HEART_e)')
for name,key in [('obj_sword','ordon_sword'),('obj_shield','ordon_shield'),('obj_wood_statue','wood_statue')]:
    a='fopAcM_createItemForTrBoxDemo(&current.pos, m_itemNo,'
    edit(name,a,a.replace('m_itemNo','cr_gift("'+key+'",m_itemNo)'))
edit('e_th_ball','&i_this->current.pos, dItemNo_IRONBALL_e,','&i_this->current.pos, cr_gift("ball_and_chain:D_MN11",dItemNo_IRONBALL_e),')
edit('e_rdb','changeDemoMode(11, 32, 0, 0);','changeDemoMode(11, cr_gift("bulblin_key:D_MN09",32), 0, 0);')
# Commit a Poe's reward in the same state transition that persists its switch.
# The actor may not get another tick after a save/warp. The subsequent demo
# is presentation only (daDitem_c::actionEvent checks argument bit 1).
after('e_hp','#include "d/actor/d_a_alink.h"','#include "d/d_item.h"')
edit('e_hp','''dComIfGs_addPohSpiritNum();

        field_0x784 = -1;''','''field_0x784 = -1;
        if (cr_active()) {
            const u8 reward = cr_pick(3,bitSw,dItemNo_POU_SPIRIT_e);
            execItemGet(reward);
            if (auto* link = daAlink_getAlinkActorClass()) {
                link->procWolfAtnActorMoveInit();
                field_0x784 = fopAcM_createItemForPresentDemo(&current.pos,reward,1,-1,-1,NULL,NULL);
            }
            if (field_0x784 == -1) field_0x788 = 1;
        } else dComIfGs_addPohSpiritNum();''')
edit('e_hp','if (player->eventInfo.chkCondition(8)) {','if (player && player->eventInfo.chkCondition(8)) {')
edit('e_po','&a_this->current.pos, 0xE0, 0,','&a_this->current.pos, cr_pick(3,i_this->BitSW,0xE0), 0,')
edit('e_po','dComIfGs_addPohSpiritNum();','if(!cr_active()) dComIfGs_addPohSpiritNum();')
edit('d_item','void item_func_POU_SPIRIT() {}','''void item_func_POU_SPIRIT() {
    if(cr_active()) {
        dComIfGs_addPohSpiritNum();
        if(dComIfGs_getPohSpiritNum()==20)dComIfGs_onEventBit(dSv_event_flag_c::saveBitLabels[457]);
    }
}''')
a='''dComIfGs_onItemFirstBit(dItemNo_MASTER_SWORD_e);
        dMeter2Info_setSword(dItemNo_MASTER_SWORD_e, false);
        dComIfGs_setSelectEquipSword(dItemNo_MASTER_SWORD_e);'''
edit('obj_master_sword',a,'''if(cr_active()) {
            cr_award("master_sword");
            cr_award("shadow_crystal");
        }else{
            '''+a+'\n        }')
for i in [0,1,2,4,5,6]:
    a='dComIfGs_onCollect'+('Crystal('+str(i) if i<3 else 'Mirror('+str(i-3))+');'
    edit('obj_bosswarp',a,f'if(!cr_dungeon({i})) '+a)
after('b_ds','dComIfGs_onStageBossEnemy(0x13);','cr_dungeon(3);')
a='''dComIfGs_onItemFirstBit(dItemNo_HORSE_FLUTE_e);
        dComIfGs_setItem(SLOT_21, dItemNo_HORSE_FLUTE_e);'''
edit('d_s_play',a,'if(cr_active()) cr_award("ilia_memory"); else {\n        '+a+'\n        }')
after('d_file_select','void dFile_select_c::_create() {','cr_unload();')
after('d_file_select','dComIfGs_setHorseName(mpName->getInputStrPtr());','cr_file(1,mSelectNum);')
after('d_file_select','dComIfGs_setCardToMemory((u8*)mSaveData, mSelectNum);','cr_file(0,mSelectNum);')
before('d_save','memcpy(card_ptr, savedata, sizeof(dSv_save_c));','if (cr_active()) cr_file(2,dataNum);')
after('d_file_select','memcpy(dstData, srcData, sizeof(SaveDataBuf));','cr_copy_doc(mCpDataNum,dstData);')
for p,s in changes.items():
    p.write_text('''extern bool cr_active();
extern bool cr_is_replaced(const void*);
extern bool cr_wolf_actor(const void*);
extern unsigned char cr_gift(const char*, unsigned char);
extern unsigned char cr_pick(int,int,unsigned char);
extern unsigned char cr_field(void*,int,unsigned char);
extern void cr_field_forget(const void*);
extern unsigned char cr_field_original(const void*,unsigned char);
extern unsigned char cr_field_commit(const void*,int,unsigned char);
extern bool cr_restore_drop_motion(unsigned,float&,float&);
extern void cr_award(const char*);
extern bool cr_dungeon(int);
extern void cr_file(int,unsigned);
extern void cr_copy_doc(unsigned,unsigned char*);
extern void cr_unload();
'''+s,encoding='utf-8',errors='surrogateescape')
print('Patched',len(changes),'reward and save source files')
