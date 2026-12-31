// Native message and story flow bridge for the 1.0.6 randomizer.
// Mirrors the static hooks in TwilitRealm's messages.cpp, without requiring
// the Dusklight resource service or its game-engine memory layout.
#include "randomizer_context.hpp"
#include "stages.h"
#include "d/actor/d_a_alink.h"
#include "d/d_com_inf_game.h"
#include "d/d_item.h"
#include "d/d_kankyo.h"
#include "d/d_save.h"
#include "tables.hpp"
#include <cstdio>

bool cr_active();
void cr_award(const char*);
int cr_named(const char*,u8,u8*);
int getStageID(const char*);
u16 getItemMessageID(u8);
u8 getAncientDocumentNum();
void offWarashibeItem(u8);

namespace crflow {
namespace {
bool ready=false;
std::array<Plan,groups> plans;
std::array<Resource,groups> resources;
std::array<bool,groups> failed{};
}
}

void cr_flow_reset() {
    using namespace crflow;
    // Called between scenes. A new seed can reuse the same message IDs
    // with entirely different hints, rewards and branch destinations.
    ready=false;
    for (auto& plan:plans) plan.labels.clear();
    for (auto& bank:resources) bank=Resource{};
    failed.fill(false);
}

void cr_flow_init() {
    using namespace crflow;
    cr_flow_reset();
    auto& ctx=randomizer_GetContext();
    for (unsigned i=0;i<groups;++i) plans[i].prepare(ctx,i);
    unsigned actors=0;
    auto bind=[&](unsigned key,Context::ActorData& actor) {
        if (actor.flow.empty()) return;
        check((key>>16)<78,"Unknown sign stage");
        plans.at(allStageMessageGroups[key>>16]).bind(actor);
        ++actors;
    };
    for (auto& [key,patches]:ctx.mObjectPatches)
        for (auto& [id,actor]:patches) bind(key,actor);
    for (auto& [key,additions]:ctx.mObjectAdditions)
        for (auto& actor:additions) bind(key,actor);
    ready=true;
    std::fprintf(stderr,"Prepared %zu flow nodes, %zu custom messages and %u sign references\n",
                 ctx.mFlowNodes.size(),ctx.mCustomMessages.size(),actors);
}

void* cr_flow_resource(void* original,int group) {
    using namespace crflow;
    // Group 0 is mounted as the new play scene creates its message object.
    // File selection prepares the seed before the first gameplay scene.
    if (!ready || !cr_active() || !original || group<0 || group>=int(groups) || failed[group]) return original;
    auto& bank=resources[group];
    if (bank.contents.empty()) {
        try {
            Resource created;
            created.build(static_cast<const u8*>(original),randomizer_GetContext(),plans[group],group,0);
            bank=std::move(created);
            std::fprintf(stderr,"Activated dialogue group %d, %u extra messages\n",group,bank.messageCount);
        } catch(const std::exception& ex) {
            std::fprintf(stderr,"Using original dialogue group %d: %s\n",group,ex.what());
            failed[group]=true;
            return original;
        }
    }
    return bank.contents.data();
}

int cr_flow_group(unsigned messageId,int fallback) {
    using namespace crflow;
    if (!ready || !cr_active() || messageId<customMessage || messageId>=customMessage+groups*256) return fallback;
    unsigned group=(messageId-customMessage)>>8;
    return (messageId&255)<resources[group].messageCount ? int(group) : fallback;
}

int cr_flow_actor_group(int flowId,int fallback) {
    using namespace crflow;
    if (!ready || !cr_active() || flowId<int(customFlow) || flowId>=int(customFlow+groups*256)) return fallback;
    unsigned group=(flowId-customFlow)>>8;
    return (flowId&255)<plans[group].labels.size() ? int(group) : fallback;
}

unsigned cr_flow_message(unsigned id,int group) {
    if (!cr_active()) return id;
    if (group==2 && id==6531 && !dComIfGs_isEventBit(0x6308)) {
        u8 resolved=0xff;
        if (cr_named("shad_dominion_rod",dItemNo_COPY_ROD_2_e,&resolved)==0 && resolved!=0xff) {
            id=getItemMessageID(resolved);
            // This check also completes a patched dialogue event. Commit
            // its bit before delivering so repeated re-resolution is safe.
            dComIfGs_onEventBit(0x6308);
            cr_award("shad_dominion_rod");
            group=0;
        }
    }
    if (group==0 && (id==325 || id==335)) {
        unsigned amount=(id==325?dComIfGs_getPohSpiritNum():getAncientDocumentNum())+1;
        crflow::resources[0].format(id,amount);
    }
    return id;
}

unsigned cr_flow_query(unsigned op,unsigned parameter,unsigned count) {
    if (!cr_active()) return 0;
    unsigned result=0;
    if (op==53 && parameter<std::size(dSv_event_flag_c::saveBitLabels)) {
        result=dComIfGs_isEventBit(dSv_event_flag_c::saveBitLabels[parameter])?1:0;
    } else if (op==54) {
        bool available=!dKy_darkworld_check() && !daAlink_c::checkForestOldCentury()
            && (daAlink_c::checkField() || daAlink_c::checkCastleTown())
            && !daAlink_c::checkStageName("R_SP161");
        result=available?0:1;
    } else if (op==55) {
        const auto stage=getStageID(nullptr);
        result=(stage>=0 && stage<=Darkhammer) ?
            (randomizer_GetContext().mReturnToPlaceOverrides.contains(stage)?0:1) : 2;
    }
    return result<count ? result : 0;
}

int cr_flow_event(unsigned op,const unsigned char* parameters) {
    if (!cr_active()) return 1;
    const auto value=crflow::load<std::uint32_t>(parameters);
    if (op==43) {
        if (daPy_py_c::checkNowWolf()) g_randomizerState.setHasPendingToDChange(true);
        else g_randomizerState.handleTimeOfDayChange();
    } else if (op==44) {
        randomizer_returnToSpawn(value!=0);
    } else if (op==45 && value>=dItemNo_LETTER_e && value<=dItemNo_IRIAS_PENDANT_e) {
        offWarashibeItem(static_cast<u8>(value));
    }
    return 1;
}
