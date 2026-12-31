"""Adapt the grant sites from Dusklight 2.0.4 to Courage Reborn 1.0.0.

Run in the build root before compiling the CR actor units. Actor fields,
process ids and the game's event/animation sequence remain native to CR.
"""
from pathlib import Path
import re
import textwrap

API = """extern bool cr_active();
extern int cr_named(const char*, unsigned char, unsigned char*);
extern unsigned char cr_gift(const char*, unsigned char);
extern unsigned char cr_pick(int, int, unsigned char);
"""

def apply(root=Path("cr/src/d")):
    changed={}
    def path(name):
        return root/("actor/" if name.startswith("d_a_") else "")/(name+".cpp")
    def get(name):
        if name not in changed:
            changed[name]=path(name).read_text(encoding="utf-8")
        return changed[name]
    def edit(name,needle,body):
        s=get(name)
        if s.count(needle)!=1:
            raise ValueError(f'{name} expected 1 occurrence of {needle[:80]!r}, found {s.count(needle)}')
        changed[name]=s.replace(needle,body)
    def before(name,first_line,code):
        match=re.search(r'^([ \t]*)'+re.escape(first_line),get(name),re.M)
        if not match: raise ValueError(f'{name}: missing {first_line}')
        indent=match.group(1)
        edit(name,first_line,('\n'+indent).join(textwrap.dedent(code).strip().splitlines())+'\n'+indent+first_line)

    # Named hand-offs. Change only the item designated for the existing demo.
    before("d_a_npc_chin","fpc_ProcID itemId2 = fopAcM_createItemForPresentDemo", """
        if (itemId1 == dItemNo_ARROW_LV2_e) itemId1 = cr_gift("star_reward_1", itemId1);
        else if (itemId1 == dItemNo_ARROW_LV3_e) itemId1 = cr_gift("star_reward_2", itemId1);
    """)
    before("d_a_npc_pouya","mItemPartnerId = fopAcM_createItemForPresentDemo(&current.pos, local_64,", """
        if (local_64 == dItemNo_DROP_BOTTLE_e) local_64 = cr_gift("jovani_reward_1",local_64);
        else if (local_64 == dItemNo_SILVER_RUPEE_e) local_64 = cr_gift("jovani_reward_2",local_64);
    """)
    before("d_a_npc_myna2","mItemPid = fopAcM_createItemForPresentDemo(&current.pos, itemNo,", """
        if (itemNo == dItemNo_KAKERA_HEART_e) itemNo = cr_gift("plumm_minigame_reward",itemNo);
    """)
    before("d_a_npc_kkri","mItemPartnerId = fopAcM_createItemForPresentDemo(&current.pos, item_no,", """
        switch (item_no) {
        case dItemNo_OIL_BOTTLE3_e: item_no = cr_gift("coro_bottle",item_no); break;
        case dItemNo_KANTERA_e: item_no = cr_gift("coro_lantern",item_no); break;
        case dItemNo_KEY_OF_FILONE_e: item_no = cr_gift("coro_gate_key",item_no); break;
        default: break;
        }
    """)
    before("d_a_npc_gra","field_0x1480 =\n                    fopAcM_createItemForPresentDemo", """
        if (sp8 == dItemNo_BOMB_IN_BAG_e) {
            sp8 = cr_gift("goron_reward:F_SP113",sp8);
        } else if ((sp8 == dItemNo_HYLIA_SHIELD_e && !strcmp(dComIfGp_getStartStageName(),"R_SP160")) ||
                   (sp8 == dItemNo_ARROW_30_e && !strcmp(dComIfGp_getStartStageName(),"F_SP116"))) {
            sp8 = cr_pick(4,sp8,sp8);
        }
    """)
    before("d_a_npc_grc","mItemID = fopAcM_createItemForPresentDemo(&current.pos, i_itemNo,", """
        if (!strcmp(dComIfGp_getStartStageName(),"R_SP160") &&
            (i_itemNo == dItemNo_RED_BOTTLE_e || i_itemNo == dItemNo_OIL_BOTTLE_e))
            i_itemNo = cr_pick(4,i_itemNo,i_itemNo);
    """)
    before("d_shop_system","mItemPartnerId = fopAcM_createItemForPresentDemo(&current.pos, itemNo,", """
        if (itemNo == dItemNo_HALF_MILK_BOTTLE_e) itemNo = cr_gift("sera_reward",itemNo);
    """)
    before("d_shop_system","mItemPartnerId =\n                    fopAcM_createItemForPresentDemo(&current.pos, itemNo,", """
        if (cr_active() && itemNo >= 0 && (itemNo & 255) != 255)
            itemNo = cr_pick(4,itemNo & 255,itemNo & 255);
    """)
    before("d_a_tag_statue_evt","mItemId =\n                    fopAcM_createItemForTrBoxDemo(&current.pos, item,", """
        item = cr_pick(6,0,item);
    """)
    # The NPC receives the insect id and awards a reward at different steps
    # of the same conversation. Keep them paired, consuming only on success.
    before("d_a_npc_ins","int daNpcIns_c::Delete() {", """
        static daNpcIns_c* crAgitha = nullptr;
        static unsigned char crInsect = 255;
    """)
    edit("d_a_npc_ins","int daNpcIns_c::Delete() {","""int daNpcIns_c::Delete() {
    if (crAgitha == this) { crAgitha = nullptr; crInsect = 255; }""")
    edit("d_a_npc_ins","dMsgObject_setInsectItemNo(type);","""dMsgObject_setInsectItemNo(type);
                    if (cr_active()) { crAgitha = this; crInsect = type; }""")
    edit("d_a_npc_ins","mInsectMsgNo = 0x719;","""mInsectMsgNo = 0x719;
                    if (crAgitha == this) { crAgitha = nullptr; crInsect = 255; }""")
    before("d_a_npc_ins","mItemID = fopAcM_createItemForPresentDemo(&current.pos, itemNo,", """
        if (crAgitha == this && crInsect != 255)
            itemNo = cr_pick(5,crInsect,itemNo);
    """)
    edit("d_a_npc_ins","daPy_getPlayerActorClass()->cancelOriginalDemo();\n                                s16 eventIdx",
         """if (crAgitha == this) { crInsect = 255; crAgitha = nullptr; }
                                daPy_getPlayerActorClass()->cancelOriginalDemo();
                                s16 eventIdx""")

    # The official lure and bobber hooks suppress grants *inside* their
    # callbacks. Drain the result after the corresponding post hook, once.
    before("d_a_mg_rod","static void lure_heart(dmg_rod_class* i_this) {", """
        static unsigned char crCaughtItem = 255;
        static void crDeliverCatch() {
            const unsigned char id = crCaughtItem;
            crCaughtItem = 255;
            if (id != 255) execItemGet(id);
        }
    """)
    edit("d_a_mg_rod","execItemGet(dItemNo_KAKERA_HEART_e);",
         """if (cr_active()) crCaughtItem = cr_gift("fishing_heart_piece",dItemNo_KAKERA_HEART_e);
                else execItemGet(dItemNo_KAKERA_HEART_e);""")
    edit("d_a_mg_rod","dComIfGs_setEmptyBottle();",
         """if (cr_active()) crCaughtItem = cr_gift("fishing_bottle",dItemNo_EMPTY_BOTTLE_e);
                else dComIfGs_setEmptyBottle();""")
    for fn in ["lure_heart","uki_catch"]:
        edit("d_a_mg_rod",fn+"(i_this);",fn+"(i_this);\n        crDeliverCatch();")

    # Match the Prayer cut through CR's native event data types. Avoid the
    # hard-coded big-endian stream offset used by the other engine.
    before("d_event_manager","bool dEvent_manager_c::setObjectArchive(char* arcname) {", """
        static const void* crPrayerHeader = nullptr;
    """)
    edit("d_event_manager","bool dEvent_manager_c::setObjectArchive(char* arcname) {",
         """bool dEvent_manager_c::setObjectArchive(char* arcname) {
    crPrayerHeader = nullptr;""")
    edit("d_event_manager","int base_status = mEventList[BASE_ACTOR].init((char*)rt, -1);",
         """int base_status = mEventList[BASE_ACTOR].init((char*)rt, -1);
        if (rt && cr_active() && !strcmp(arcname,"Prayer"))
            crPrayerHeader = mEventList[BASE_ACTOR].getHeaderP();""")
    edit("d_event_manager","return getSubstance(data, datatype);", """void* result = getSubstance(data, datatype);
    if (result && crPrayerHeader && mCurrentEvType == BASE_ACTOR &&
        crPrayerHeader == getBase().getHeaderP() && data->getType() == dEvDtData_c::TYPE_INT &&
        data->getNumber() >= 1 && !strcmp(dataname,"prm0") && cr_active()) {
        const char* cut = getMyNowCutName(staffId);
        int* item = static_cast<int*>(result);
        if (cut && !strcmp(cut,"011get_item") && *item == 0x21)
            *item = cr_gift("prayer_reward",0x21);
    }
    return result;""")

    # Only preview the Rutela cut here. Her actual grant runs separately.
    # A missing field model must keep CR's original representation.
    edit("d_a_obj_zcloth","m_itemNo = 0x31;","""m_itemNo = 0x31;
    unsigned char display = 0x31;
    if (cr_named("zora_armor", 0x31, &display)==0 && display<255 &&
        dItem_data::getFieldArc(display) && dItem_data::getItemBmdName(display)>=0)
        m_itemNo = display;""")
    edit("d_a_obj_zcloth","CheckFieldItemCreateHeap, 0x2fb0","CheckFieldItemCreateHeap, m_itemNo == 0x31 ? 0x2fb0 : 0x8000")

    # Shelf display only. Keep m_itemNo and the shop slot intact for price,
    # stock checks and purchases. Cache the exact loaded archive until delete.
    before("d_a_shop_item","const char* daShopItem_c::getShopArcname() {", """
        #include "d/d_item_data.h"
        #include <cstdio>
        #include <unordered_map>
        namespace {
        static std::unordered_map<daShopItem_c*,unsigned char> crShopDisplay;
        static int crShopHeap(fopAc_ac_c* actor) {
            auto* shop = static_cast<daShopItem_c*>(actor);
            auto found = crShopDisplay.find(shop);
            if (found == crShopDisplay.end()) return CheckShopItemCreateHeap(actor);
            const unsigned char n = found->second;
            return shop->CreateItemHeap(dItem_data::getArcName(n), dItem_data::getBmdName(n),
                dItem_data::getBtkName(n), dItem_data::getBpkName(n), dItem_data::getBckName(n),
                dItem_data::getBxaName(n), dItem_data::getBrkName(n), dItem_data::getBtpName(n));
        }
        }
    """)
    before("d_a_shop_item","return mData[mShopItemID].get_arcName();", """
        if (auto it = crShopDisplay.find(this); it != crShopDisplay.end())
            return dItem_data::getArcName(it->second);
        if (m_itemNo != dItemNo_NONE_e && cr_active()) {
            char name[96]{};
            std::snprintf(name,sizeof(name),"shop:%s:%d:%d",dComIfGp_getStartStageName(),
                          (int)dStage_roomControl_c::getStayNo(),(int)m_itemNo);
            unsigned char display=m_itemNo;
            if (cr_named(name,m_itemNo,&display)==0 && display<255 && display!=m_itemNo &&
                dItem_data::getArcName(display) && dItem_data::getBmdName(display)>=0) {
                crShopDisplay[this]=display;
                return dItem_data::getArcName(display);
            }
        }
    """)
    before("d_a_shop_item","return HeapSizeTbl[a_ShopItemID];","if (crShopDisplay.count(this)) return 0x8000;")
    before("d_a_shop_item","return mData[mShopItemID].get_tevfrm();","""if (auto it=crShopDisplay.find(this); it!=crShopDisplay.end()) return dItem_data::getTevFrm(it->second);""")
    before("d_a_shop_item","return mData[mShopItemID].get_btpfrm();","if (crShopDisplay.count(this)) return -1;")
    before("d_a_shop_item","return mData[mShopItemID].get_flag() & i_flag;","if (crShopDisplay.count(this)) return i_flag;")
    before("d_a_shop_item","home.pos = current.pos;","""if (crShopDisplay.count(this)) scale.setall(1.0f);""")
    edit("d_a_shop_item","current.pos.y + mData[mShopItemID].get_offsetY()",
        "current.pos.y + (crShopDisplay.count(this) ? (mShopItemID == SHOP_ITEMNO_ARMOR ? 60.0f : 15.0f) : mData[mShopItemID].get_offsetY())")
    edit("d_a_shop_item","fopAcM_entrySolidHeap(this, CheckShopItemCreateHeap,", "fopAcM_entrySolidHeap(this, crShopHeap,")
    edit("d_a_shop_item","DeleteBase(getShopArcname());","DeleteBase(getShopArcname());\n    crShopDisplay.erase(this);")
    for name,body in changed.items():
        path(name).write_text(API+body,encoding='utf-8')
    print("Installed 1.0.6 NPC, shop, bug, statue and fishing routes in",len(changed),"Courage Reborn sources.")
    return changed

if __name__=="__main__":
    apply()
