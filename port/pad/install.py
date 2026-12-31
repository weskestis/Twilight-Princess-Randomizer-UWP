"""Adapt Courage Reborn's existing Creact menus to the Xbox controller."""
from pathlib import Path
import sys

pc = Path(sys.argv[1]).resolve() / "pc"
here = Path(__file__).resolve().parent


def edit(file, before, after):
    path = pc / file
    source = path.read_text(encoding="utf-8")
    if source.count(before) != 1:
        raise RuntimeError(f"Changed Xbox input patch point in {file}: {before[:65]!r}")
    path.write_text(source.replace(before, after), encoding="utf-8", newline="\n")


overlay = "src/ui/overlay.cpp"
header = "include/cr/ui/overlay.hpp"
setup = "src/core/input/setup.cpp"
edit(header, "        StickNavigation stickNavigation_;", """        StickNavigation stickNavigation_;
        bool handleXboxEvent(void *event);
        void releaseMenuPad();
        std::uint32_t viewHeldBy_ = 0;
        std::uint32_t menuPad_ = 0;
        bool releasePad_ = false;""")
edit(overlay, """    void Overlay::onEvent(void *sdlEvent) {
        Overlay &self = overlay();
        if (self.chainedOnEvent_ && !self.textCapture_)
            self.chainedOnEvent_(sdlEvent);
        self.processEvent(sdlEvent);
    }""", (here / "controller.inc").read_text(encoding="utf-8").rstrip())
# Only open a recovered overlay for the controller that asked for it.
# A disconnect between creation and the first host tick cancels the request.
edit(overlay, """        if (phase() == Phase::Game)
            defer([this] { openMenu(kPauseScreen); });""", """        if (phase() == Phase::Game && menuPad_ != 0)
            defer([this, pad = menuPad_] {
                if (phase() == Phase::Game && menuPad_ == pad && !visible_)
                    openMenu(kPauseScreen);
            });""")
edit(overlay, """    void Overlay::tick(float dt) {
        runDeferred();""", """    void Overlay::tick(float dt) {
        releaseMenuPad();
        runDeferred();""")
edit(overlay, """        visible_ = visible;
        if (!visible_) {""", """        visible_ = visible;
        if (!visible_) {
            textCapture_ = false;
            releasePad_ = true;
            menuPad_ = 0;""")
edit(overlay, """        collectTexture_ = 0;
        return open(config);""", """        collectTexture_ = 0;
        if (open(config))
            return true;
        close();
        return false;""")
edit(overlay, """    void Overlay::close() {
        destroyHost();
        visible_ = false;""", """    void Overlay::close() {
        if (visible_)
            input::SetGameInputBlocked(input::InputBlocker::Menu, false);
        destroyHost();
        visible_ = false;
        textCapture_ = false;
        menuPad_ = viewHeldBy_ = 0;
        releasePad_ = false;
        stickNavigation_ = {};""")

# Rebinding gameplay must never make the settings page unusable. Both the
# native role resolvers and the React prompts use standard Xbox positions.
edit(overlay, "            return ::Config::input.gamepadButtonFor(action, fallback);",
     "            (void)action;\n            return fallback;")
edit("ui/src/components/buttons/usePromptGlyph.ts", """import { useInputMethod } from "@/hooks";
import { useSettingValues } from "@/hooks/settings/useSettingValues";
import { boundGlyph } from "./boundGlyph";""", 'import { EInputMethod } from "@/types/input";')
edit("ui/src/components/buttons/usePromptGlyph.ts", """  const method = useInputMethod();
  const { values } = useSettingValues();

  return boundGlyph(method, action, values) ?? promptGlyph(method, action);""",
     "  return promptGlyph(EInputMethod.Xbox, action);")

# Rainfall supplies normalized, deadzone-adjusted axes. Keep a held navigation
# stick out of gameplay until centered, without disabling the other controls.
edit(setup, """                mState = State::Open;
            }
            out->button &= ~sMaskedButtons;""", """                mState = State::Open;
                centerLeft_ = centerRight_ = true;
            }
            waitForCenter(centerLeft_, out->stickX, out->stickY);
            waitForCenter(centerRight_, out->substickX, out->substickY);
            out->button &= ~sMaskedButtons;""")
edit(setup, "        State mState = State::Open;", """        static void waitForCenter(bool &waiting, float &x, float &y) {
            if (!waiting)
                return;
            waiting = x*x + y*y > 0.35f * 0.35f;
            if (waiting)
                x = y = 0.0f;
        }

        bool centerLeft_ = false;
        bool centerRight_ = false;
        State mState = State::Open;""")

# The tracker polls SDL directly. A chord held in Settings must be released
# before it can open the separate tracker after returning to gameplay.
edit(here.parents[1] / "full/tracker/overlay.cpp", """    if (!gameplay || !enabled()) {
        if (shown.load()) closePanel();""", """    if (!gameplay || !enabled()) {
        held=Both;
        if (shown.load()) closePanel();""")
print("Xbox View menu, controller prompts, gameplay gates and tracker handoff installed")
