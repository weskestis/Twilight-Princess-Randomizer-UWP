// The generator has already validated these records and written host-endian
// actor data. Look up the current seed directly to avoid stale stage state.
#include <bit>
#include <cstdint>
#include "randomizer_context.hpp"
#include <cstring>

int getStageID(const char*);

namespace {
using R = RandomizerContext;

bool valid_actor(const R::ActorData& actor) {
    if (actor.bytes.size() != R::ACTR_CRC_SIZE && actor.bytes.size() != R::TGSC_CRC_SIZE)
        return false;
    // Flow-bearing actors in 1.0.6 are hint signs. Do not open a completely
    // unrelated conversation if a custom node was never allocated for a sign.
    return actor.flow.empty() || actor.bytes[24] != 0 || actor.bytes[25] != 0;
}
}

// 0 keeps the actor, 1 replaces the caller's scratch record, -1 deletes it.
int cr_stage_edit(const char* stage, int room, int layer, void* actor, unsigned size) {
    if (!stage || !actor || (size != R::ACTR_CRC_SIZE && size != R::TGSC_CRC_SIZE)) return 0;
    const auto& map = randomizer_GetContext().mObjectPatches;
    const int id = getStageID(stage);
    if (id < 0 || map.empty()) return 0;
    const u32 stageKey = static_cast<u32>(id) << 16;
    const u32 roomKey = static_cast<u8>(room) << 8;
    const u32 layerKey = static_cast<u8>(layer);
    const u32 crc = getStageObjCRC32(static_cast<u8*>(actor), size);
    // Match explicit room/layer first, then stage and layer wildcard rules.
    for (const u32 key : {stageKey | roomKey | layerKey, stageKey | roomKey | 255u,
                          stageKey | 0xff00u | layerKey, stageKey | 0xffffu}) {
        const auto edits = map.find(key);
        if (edits == map.end()) continue;
        const auto hit = edits->second.find(crc);
        if (hit == edits->second.end()) continue;
        const auto& replacement = hit->second;
        if (replacement.bytes.size() == R::OBJ_DELETE_SIZE) return -1;
        if (replacement.bytes.size() != size || !valid_actor(replacement)) continue;
        std::memcpy(actor, replacement.bytes.data(), size);
        return 1;
    }
    return 0;
}

void cr_stage_visit(const char* stage, int room, int layer,
                    void (*visit)(void*, const void*, unsigned), void* data) {
    if (!stage || room < 0 || room >= 255 || !visit) return;
    const auto& map = randomizer_GetContext().mObjectAdditions;
    const int id = getStageID(stage);
    if (id < 0 || map.empty()) return;
    const u32 base = (static_cast<u32>(id) << 16) | (static_cast<u32>(room) << 8);
    const unsigned current = static_cast<u8>(layer);
    for (const unsigned candidate : {current, 255u}) {
        const auto actors = map.find(base | candidate);
        if (actors != map.end()) {
            for (const auto& actor : actors->second) {
                if (valid_actor(actor))
                    visit(data, actor.bytes.data(), static_cast<unsigned>(actor.bytes.size()));
            }
        }
        if (current == 255u) break;
    }
}
