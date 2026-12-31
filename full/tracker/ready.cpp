// Compiled with the same game headers as Courage Reborn. Stage flag
// accessors dereference StagInfo, which is absent on startup and between maps.
#include "d/d_com_inf_game.h"
#include <cstring>

bool cr_active();

bool cr_tracker_ready() {
    if (!cr_active() || !dComIfGp_getStageStagInfo() || !dComIfGp_getPlayer(0)) return false;
    const auto stage = dComIfGp_getStartStageName();
    return stage && *stage && std::strcmp(stage,"S_MV000") &&
           (std::strcmp(stage,"F_SP102") || dComIfG_play_c::getLayerNo(0) != 10);
}
