"""Wire the signed randomizer's stage edits into the PC room and player loaders."""
from pathlib import Path
import sys

def patch(cr):
    path = cr / 'src/d/d_stage.cpp'
    text = path.read_bytes().decode('utf-8','surrogateescape').replace('\r\n','\n')
    def edit(old,new,count=1):
        nonlocal text
        if text.count(old)!=count:
            raise ValueError(f"Expected {count} hits for {old!r}, found {text.count(old)}")
        text=text.replace(old,new)
    # The actor copy deliberately excludes the TGSC alignment byte. Never
    # mutate the loaded room archive with one layer's edits.
    edit('''static void dStage_actorCreate(stage_actor_data_class* i_actorData, fopAcM_prm_class* i_actorPrm) {
    dStage_objectNameInf* actorInf = dStage_searchName(i_actorData->name);''', '''
extern bool cr_active();
extern int cr_stage_edit(const char*, int, int, void*, unsigned);
extern void cr_stage_visit(const char*, int, int, void (*)(void*, const void*, unsigned), void*);

static_assert(sizeof(stage_actor_data_class) == 32, "Unexpected actor record");
static_assert(sizeof(fopAcM_prmScale_class) == 3, "Unexpected scale record");

static void dStage_actorCreate(stage_actor_data_class* i_actorData, fopAcM_prm_class* i_actorPrm,
                               unsigned cr_size = 32) {
    stage_tgsc_data_class cr_copy{};
    char* cr_name = i_actorData->name;
    if (cr_size && cr_active()) {
        std::memcpy(&cr_copy, i_actorData, cr_size);
        int cr_room = i_actorPrm->room_no;
        if (cr_room == -1) cr_room = dComIfGp_getStartStageRoomNo();
        int cr_action = cr_stage_edit(dComIfGp_getStartStageName(), cr_room,
                                      dComIfG_play_c::getLayerNo(0), &cr_copy, cr_size);
        if (cr_action < 0) {
            JKRFree(i_actorPrm);
            return;
        }
        if (cr_action > 0) {
            cr_name = cr_copy.name;
            i_actorPrm->base = cr_copy.base;
            if (cr_size == 35) i_actorPrm->scale = cr_copy.scale;
        }
    }
    dStage_objectNameInf* actorInf = dStage_searchName(cr_name);''')
    # CR's common, per-layer and door loaders all carry the TGSC scale.
    for spaces, hits in [(16,2),(12,1)]:
        prefix='appen->scale = tgsc_data->scale;\n' + ' '*spaces
        edit(prefix + 'dStage_actorCreate(actor_data, appen);',
             prefix + 'dStage_actorCreate(actor_data, appen, 35);', hits)
    # Player spawn records are handled before their 8-bit vanilla point
    # comparison. New randomizer points need their full 16-bit IDs.
    anchor='    i_stage->setPlayer(player);'
    edit(anchor,'''    stage_actor_data_class cr_point{};
    '''+anchor.lstrip())
    start=text.index('        int i;\n        for (i = 0; i < num; i++) {',text.index('static int dStage_playerInit('))
    end=text.index('        appen->base = player_data->base;',start)
    original=text[start:end]
    if 'JUT_ASSERT(1636, i != num)' not in original or len(original)>750:
        raise ValueError('Unrecognized spawn search')
    edit(original,r'''        if (cr_active()) {
            const int cr_room = i_stage->getRoomNo();
            const int cr_layer = dComIfG_play_c::getLayerNo(0);
            bool cr_found = false;
            for (int i = 0; i < num; ++i) {
                cr_point = player->m_entries[i];
                if (cr_stage_edit(dComIfGp_getStartStageName(), cr_room, cr_layer, &cr_point, 32) < 0)
                    continue;
                if (static_cast<u8>(cr_point.base.angle.z) == unk) {
                    cr_found = true;
                    break;
                }
            }
            if (!cr_found) {
                struct CrSpawn { int target; stage_actor_data_class* point; bool found; };
                CrSpawn cr_query{unk, &cr_point, false};
                cr_stage_visit(dComIfGp_getStartStageName(), cr_room, cr_layer,
                    [](void* data, const void* row, unsigned size) {
                        auto& query = *static_cast<CrSpawn*>(data);
                        if (size != 32 || std::strncmp(static_cast<const char*>(row), "Link", 7) != 0) return;
                        stage_actor_data_class entry{};
                        std::memcpy(&entry, row, 32);
                        if (entry.base.angle.z != query.target) return;
                        *query.point = entry;
                        query.found = true;
                    }, &cr_query);
                cr_found = cr_query.found;
            }
            if (!cr_found) {
                std::fprintf(stderr, "Randomizer missing spawn %d at %s room %d layer %d\n",
                             unk, dComIfGp_getStartStageName(), cr_room, cr_layer);
                JKRFree(appen);
                return 0;
            }
            player_data = &cr_point;
        } else {
''' + original + '''        }

''')
    edit('    dStage_actorCreate(player_data, appen);','    dStage_actorCreate(player_data, appen, 0);')
    # Match the upstream room reload order, between common and layer actors.
    anchor='void dStage_dt_c_roomReLoader(void* i_data, dStage_dt_c* i_stage, int param_2) {'
    edit(anchor,'''static void cr_stage_spawn_actors(dStage_dt_c* stage) {
    if (!cr_active()) return;
    cr_stage_visit(dComIfGp_getStartStageName(), stage->getRoomNo(), dComIfG_play_c::getLayerNo(0),
        [](void* user, const void* bytes, unsigned size) {
            if (std::strncmp(static_cast<const char*>(bytes), "Link", 7) == 0) return;
            auto* appen = fopAcM_CreateAppend();
            if (!appen) return;
            stage_actor_data_class actor{};
            std::memcpy(&actor, bytes, 32);
            appen->base = actor.base;
            appen->room_no = static_cast<dStage_dt_c*>(user)->getRoomNo();
            if (size == 35) {
                std::memcpy(&appen->scale, static_cast<const u8*>(bytes) + 32, 3);
            }
            dStage_actorCreate(&actor, appen, 0);
        }, stage);
}

'''+anchor)
    i=text.index('    layerActorLoader(i_data, i_stage, param_2);',text.index(anchor))
    text=text[:i]+'    cr_stage_spawn_actors(i_stage);\n'+text[i:]
    path.write_bytes(text.encode('utf-8','surrogateescape'))
    print('Connected ACTR, TGSC, room additions, player patches and 16-bit player points.')

if __name__=='__main__':
    patch(Path(sys.argv[1] if len(sys.argv)>1 else 'cr'))
