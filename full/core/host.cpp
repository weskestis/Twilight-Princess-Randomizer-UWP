#include "slot.hpp"
#include "session.hpp"
#include "randomizer_context.hpp"
#include "generator/randomizer.hpp"
#include "item.hpp"
#include "tools.h"
#include "paths.hpp"
#include "d/d_com_inf_game.h"
#include <fstream>
#include <unordered_map>
#include <cstring>
#include <array>
#include <cstddef>
#include <string>

std::filesystem::path cr_data();
std::filesystem::path cr_profile_path();
const char* cr_seed_hash();
bool cr_legacy_card();
void cr_reset_hooks();
void cr_flow_reset();
void cr_tracker_reset();
RandomizerContext WriteSeedData(randomizer::logic::world::World*);
namespace randomizer::paths {
std::filesystem::path GetRandomizerSeedsPath() { return cr_data()/"seeds"; }
}
namespace randomizer::session {
bool resolve_check(ModContext*,const ItemCheckInfo*,ItemCheckResolution*,void*);
void observe_give(ModContext*,const ItemGiveInfo*,void*);
}
namespace {
bool enabled=false, allowTransform=false, bigWallet=false;
float damage=1.f;
unsigned slot=0;
// A randomized actor can display the original item (e.g. Ook kept his
// boomerang). Track resolved checks even when the reward byte did not change.
std::unordered_map<const void*,u8> overridden;
}
bool cr_active() {return enabled;}
bool cr_is_replaced(const void* actor) {return enabled && overridden.contains(actor);}
void cr_field_forget(const void* actor) {overridden.erase(actor);}
u8 cr_field_original(const void* actor,u8 fallback) {
    if (!enabled) return fallback;
    auto it=overridden.find(actor);
    return it==overridden.end()?fallback:it->second;
}
void cr_prepare(randomizer::Randomizer& r) {
    auto* world=r.GetWorld();
    if (!world) throw std::runtime_error("Missing generated world");
    allowTransform=world->Setting("Logic Transform Anywhere")=="On";
    bigWallet=world->Setting("Logic Increase Wallet Capacity")=="On";
    auto mode=world->Setting("Logic Damage Multiplier").GetCurrentOption();
    damage=mode=="Double"?2.f:mode=="Triple"?3.f:mode=="Quadruple"?4.f:mode=="OHKO"?1000.f:1.f;
    auto ctx=WriteSeedData(world);
    ctx.mHash=r.GetConfig().GetHash();
    if(ctx.mTreasureChestOverrides.size()!=290 || ctx.mFreestandingItemOverrides.size()!=130)
       throw std::runtime_error("Incomplete location data");
    randomizer_GetContext()=std::move(ctx);
    extern void cr_flow_init();
    cr_flow_init();
    std::fprintf(stderr,"Loaded %zu named rewards, %zu Poe checks and %zu key/quest flags.\n",
        randomizer_GetContext().mItemLocations.size(), randomizer_GetContext().mPoeOverrides.size(),
        randomizer_GetContext().mStartEventFlags.size());
}
namespace {
// A slot copy and a save-as must carry the Sky Book count with the rest of
// the inventory. The first eight bytes retain the original CRSKY layout.
// The remaining bytes identify which seed the file belongs to.
constexpr std::array<u8,6> skyTag={'C','R','S','K','Y',1};
static_assert(sizeof(dSv_reserve_c)==80);
void store_sky(u8* record,u8 count) {
    std::memcpy(record,skyTag.data(),skyTag.size());
    record[6]=count>6?6:count;
    record[7]=static_cast<u8>(~record[6]);
}
u8 read_sky(const u8* record,unsigned source) {
    if(!std::memcmp(record,skyTag.data(),skyTag.size()) &&
       record[6]<=6 && (record[6]^record[7])==255)return record[6];
    // Pre-migration 0.3.1 profiles kept the count outside the card.
    std::ifstream in(cr_profile_path()/("sky-"+std::to_string(source)+".dat"),std::ios::binary);
    int value=in.get();
    return value>=0 && value<=6?static_cast<u8>(value):0;
}
}
void cr_doc(bool write,u8& n){
    auto* record=reinterpret_cast<u8*>(&dComIfGs_getSaveData()->reserve);
    if(write)store_sky(record,n);
    else n=read_sky(record,slot);
}
void cr_copy_doc(unsigned source,unsigned char* target){
    // Ordinary and tagged slots have already been copied byte for byte.
    // Only a legacy card can require migration from a per-slot count file.
    if(!cr_legacy_card() || source>=3 || !target)return;
    auto* record=target+offsetof(dSv_save_c,reserve);
    if(crslot::tagged(record))return;
    store_sky(record,read_sky(record,source));
}
void cr_file(int action,unsigned index) {
    const char* hash=cr_seed_hash();
    if(!hash || !*hash || index>=3)return;
    slot=index;
    auto* record=reinterpret_cast<u8*>(&dComIfGs_getSaveData()->reserve);
    if(action==2){
        if(enabled) {
            saveAncientDocumentNum();
            crslot::write(record,hash);
        }
        return;
    }
    g_randomizerState=RandomizerState{};
    overridden.clear();
    randomizer::item::apply_item_data_tables();
    enabled=true;
    if(action==1){
        setAncientDocumentNum(0);
        randomizer::session::setupRandomizerFile();
        saveAncientDocumentNum();
        crslot::write(record,hash);
    }else loadAncientDocumentNum();
    g_randomizerState.setRoomReloadingState(true);
    std::fprintf(stderr,"Randomizer save %u %s\n",slot,action?"started":"loaded");
}
void cr_unload(){
    enabled=false;
    randomizer::item::restore_item_data_tables();
    g_randomizerState=RandomizerState{};
    cr_reset_hooks();
    setAncientDocumentNum(0);
    slot=0;
    overridden.clear();
}
// Use at file selection, after the previous scene and its message objects
// have been destroyed. Never mutate an existing slot while switching worlds.
void cr_release_seed(){
    cr_unload();
    cr_tracker_reset();
    cr_flow_reset();
    randomizer_GetContext()=RandomizerContext{};
    bigWallet=allowTransform=false;
    damage=1.f;
}
void cr_update(){
    if(enabled && dComIfGp_getStageStagInfo() && dComIfGp_getPlayer(0) && !playerIsOnTitleScreen())
        randomizer::session::update();
    else if(enabled)g_randomizerState.setRoomReloadingState(true);
}
int cr_named(const char* name,u8 original,u8* out){
    if(!enabled || !name || !out)return MOD_ERROR;
    ItemCheckInfo info{name,nullptr,original,original,original,false};
    ItemCheckResolution result{original,0xff,false};
    if(!randomizer::session::resolve_check(nullptr,&info,&result,nullptr))return MOD_ERROR;
    *out=result.item;
    return MOD_OK;
}
u8 cr_gift(const char* name,u8 original){
    u8 result=original;
    if(cr_named(name,original,&result)==MOD_OK){
        ItemGiveInfo info{name,nullptr,result,ITEM_GIVE_ORIGIN_GAME};
        randomizer::session::observe_give(nullptr,&info,nullptr);
        if(result==0xff) return original;
    }
    return result;
}
u8 cr_pick(int kind,int flag,u8 original) {
    if(!enabled)return original;
    const char* stage=dComIfGp_getStartStageName();
    if(!stage || flag<0 || flag>255)return original;
    std::array<char,96> name{};
    switch(kind){
        case 1: std::snprintf(name.data(),name.size(),"chest:%s:%d",stage,flag);break;
        case 2: std::snprintf(name.data(),name.size(),"freestanding:%s:%d",stage,flag);break;
        case 3: std::snprintf(name.data(),name.size(),"poe:%s:%d",stage,flag);break;
        case 4: std::snprintf(name.data(),name.size(),"shop:%s:%d:%d",stage,(int)dStage_roomControl_c::getStayNo(),flag);break;
        case 5: std::snprintf(name.data(),name.size(),"bug:%d",flag);break;
        case 6: std::snprintf(name.data(),name.size(),"sky:%s:%d",stage,(int)dStage_roomControl_c::getStayNo());break;
        case 7: std::snprintf(name.data(),name.size(),"boss:%s",stage);break;
        default:return original;
    }
    return cr_gift(name.data(),original);
}
u8 cr_field(void* ptr,int flag,u8 original){
    // Preview only. A room load must not mark Ook's location collected.
    overridden.erase(ptr);
    if(!enabled || flag<0 || flag>255)return original;
    const char* stage=dComIfGp_getStartStageName();
    if(!stage)return original;
    std::array<char,96> name{};
    std::snprintf(name.data(),name.size(),"freestanding:%s:%d",stage,flag);
    u8 result=original;
    if(cr_named(name.data(),original,&result)!=MOD_OK || result==0xff)return original;
    overridden.emplace(ptr,original);
    return result;
}
u8 cr_field_commit(const void* ptr,int flag,u8 shown) {
    if(!cr_is_replaced(ptr))return shown;
    // Re-evaluate progressive rewards when collected, without changing the
    // model byte used for unloading the resource archive.
    return cr_pick(2,flag,cr_field_original(ptr,shown));
}
void cr_award(const char* name) {
    if(!enabled)return;
    u8 item=cr_gift(name,0xff);
    if(item!=0xff) randomizer::item::exec_item_get(item);
}
bool cr_dungeon(int dungeon) {
    if(!enabled)return false;
    constexpr const char* table[]={"dungeon_reward:D_MN05","dungeon_reward:D_MN04","dungeon_reward:D_MN01","dungeon_reward:D_MN10","dungeon_reward:D_MN11","dungeon_reward:D_MN06","dungeon_reward:D_MN07"};
    if(dungeon<0 || dungeon>6)return false;
    u8 item=cr_gift(table[dungeon],0xff);
    if(item==0xff)return false;
    randomizer::item::exec_item_get(item);
    return true;
}

bool cr_transform_anywhere(){return enabled && allowTransform;}
bool cr_big_wallet(){return enabled && bigWallet;}
float cr_damage(float regular){return enabled?damage:regular;}
