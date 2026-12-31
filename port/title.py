"""Loop only the opening scene's idle trailer transition on Xbox."""
from pathlib import Path
import sys


def patch(root):
    path = root / "src/d/d_s_play.cpp"
    code = path.read_text(encoding="utf-8")
    marker = "Xbox title loop: restarting opening"
    if marker in code:
        return
    start = code.index("static int dScnPly_Draw(dScnPly_c* i_this) {")
    end = code.index("    dMdl_mng_c::reset();", start)
    draw = code[start:end]
    anchor = "        if (dComIfGp_isEnableNextStage()"
    if draw.count(anchor) != 1 or draw.index(anchor) < draw.index("!dComIfG_resetToOpening(i_this)"):
        raise RuntimeError("Unexpected opening scene transition code")
    # Opening and gameplay share the draw routine. The real opening request
    # recreates the title actor. Changing just the destination map would not.
    draw = draw.replace(anchor, r'''        // Leave pending Start/A requests and the opening reload alone.
        const bool opening = fpcM_GetName(i_this) == fpcNm_OPENING_SCENE_e;
        const bool nextReady = dComIfGp_isEnableNextStage() && !(opening && fopOvlpM_IsDoingReq());
        if (nextReady && opening && !strcmp(dComIfGp_getNextStageName(), "S_MV000")) {
            std::fprintf(stderr, "Xbox title loop: restarting opening\n");
            dComIfG_changeOpeningScene(i_this, fpcNm_OPENING_SCENE_e);
            mDoAud_bgmStop(30);
            mDoAud_resetProcess();
        } else if (nextReady''')
    code = code[:start] + draw + code[end:]
    code = code.replace("#include <cstring>", "#include <cstring>\n#include <cstdio>", 1)
    path.write_text(code, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
