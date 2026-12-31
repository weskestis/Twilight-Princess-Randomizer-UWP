"""Build the upstream pause UI on Xbox. Keep initial boot and saves native."""
import json, sys
from pathlib import Path

pc = Path(sys.argv[1]) / "pc"
src = pc / "src"
def edit(file, anchor, new):
    s = file.read_text(encoding="utf8")
    if s.count(anchor) != 1:
        raise RuntimeError(f"Check {file} near {anchor!r}")
    file.write_text(s.replace(anchor, new), encoding="utf8")

def omit(file, begin, end):
    s = file.read_text(encoding="utf8")
    i = s.index(begin)
    edit(file, s[i:s.index(end, i)], "")

main = src / "main_pc.cpp"
omit(main, "#if CR_UI_CREACT\n    template<typename Finished>", "    bool mountUserDisc(")
omit(main, "#if CR_UI_CREACT\n    if (const std::string reportName", '    LOG_INFO("Starting Courage Reborn...')
omit(main, "#if CR_UI_CREACT\n    cr::report::facts::start();", "#if CR_UI_CREACT\n    const int creactMode")
for first in ("    cr::updater::start();", "    cr::report::shutdown();", "            cr::report::facts::track(running);"):
    s = main.read_text(encoding="utf8")
    i = s.index("#if CR_UI_CREACT\n" + first)
    edit(main, s[i:s.index("#endif\n", i)+7], "")

# Older UWP profiles have CREACT_DISABLED saved. Enable the overlay on
# upgrade. Never launch the desktop save manager for a randomized card.
edit(main, '    config.backend = "sdl3gpu";', '''    if (Config::game.creact_mode.value == CREACT_DISABLED || cr_savepath())
        Config::game.creact_mode.value = CREACT_BOOT_SKIP;
    config.backend = "sdl3gpu";''')
edit(main, '    const int creactMode = Config::game.creact_mode.value;', '''    const int creactMode = Config::game.creact_mode.value;
    std::fprintf(stderr, "Opening Courage Reborn overlay (mode %d)\\n", creactMode);''')
edit(main, '        LOG_ERROR("creact overlay failed to open: {}", cr::ui::overlay().error());',
           '''        LOG_ERROR("creact overlay failed to open: {}", cr::ui::overlay().error());
        std::fprintf(stderr, "PC overlay unavailable. Continuing to the game.\\n");''')
game = src / "ui/bridge/modules/game.cpp"
# The report transport is offline. Do not read back and encode a full frame
# on every View press. Explicit user screenshots still use the gallery.
edit(src / "ui/overlay.cpp", """        if (phase() == Phase::Game && !visible_ && screen == kPauseScreen)
            report::screen::capture();
""", "")
edit(game, '#include "cr/ui/bridge/module.hpp"', '#include "cr/ui/bridge/module.hpp"\nextern const char* cr_savepath();')
edit(game, '                leaveGame();', '''                // Randomized files must go through dFile_select, which
                // sets up the progression flags and seed-specific tracker.
                if (cr_savepath()) {
                    overlay().closeMenu();
                    return;
                }
                leaveGame();''')
# The package mounts local data before opening the menu. No PC network,
# file-picker, child process, installer, or crash-report transport is linked.
with (pc/"cmake/modules/port.cmake").open("a", encoding="utf8") as out:
    out.write('''
list(FILTER PORT_SOURCES EXCLUDE REGEX "/src/(net|updater|modbrowser|report)/")
list(FILTER PORT_SOURCES EXCLUDE REGEX "/src/ui/(setup|bridge/modules/(setup|report|updates))[.]cpp$")
list(APPEND PORT_SOURCES "\x24{CMAKE_CURRENT_SOURCE_DIR}/src/report/screen.cpp")
''')
edit(pc/'cmake/deps/dependencies.cmake', 'target_link_libraries(courage PRIVATE winhttp bcrypt)', '# Offline AppContainer')
(src/"ui/bridge/modules/xbox.cpp").write_text('''#include "cr/ui/bridge/module.hpp"
namespace cr::ui::bridge {
namespace {
class XboxServices final : public Module {
public:
    XboxServices() {
        answer("setup/state", &XboxServices::setupState);
        answer("updater/state", &XboxServices::updates);
        answer("report/state", &XboxServices::reportState);
        answer("report/facts", &XboxServices::facts);
    }
private:
    static Json setupState(const Json &) {
        return {{"active", false}, {"step", "finished"}, {"path", ""}, {"isFolder", false},
                {"done", 0}, {"total", 0}, {"error", ""}};
    }
    static Json updates(const Json &) {
        return {{"phase", "idle"}, {"current", "0.3.6.3"}, {"canInstall", false},
                {"latest", nullptr}, {"updated", nullptr}, {"releases", Json::array()},
                {"error", ""}, {"received", 0}, {"total", 0}};
    }
    static Json reportState(const Json &) {
        return {{"phase", "idle"}, {"reportId", nullptr}, {"error", nullptr},
                {"folder", ""}, {"progress", 0}, {"crash", nullptr}};
    }
    static Json facts(const Json &) {
        return {{"available", false}, {"version", "0.3.6.3"}, {"system", "Xbox"},
                {"memory", ""}, {"graphics", "D3D12"}, {"place", ""}, {"mods", 0},
                {"screenshot", nullptr}};
    }
};
CR_BRIDGE_MODULE(XboxServices)
}
}
''', encoding="utf8")
edit(src/"ui/open_folder.cpp", '#ifdef __SWITCH__\n        LOG_WARN("cannot open {} on Switch", url);',
     '#if defined(CR_PLATFORM_UWP)\n        LOG_WARN("Use Xbox Device Portal to manage local files");')
edit(pc/"ui/src/parts/pause/pauseItems.ts", '''  { key: EPauseItem.Updates, label: "Check for Updates", hint: "See what's new and update the game" },''', "")
theme = pc/"ui/public/theme.json"
data = json.loads(theme.read_text(encoding="utf8"))
data["audio"]["tracks"] = {}
theme.write_text(json.dumps(data, indent=2), encoding="utf8")
print("Courage Reborn in-game UI enabled with offline Xbox services")
edit(pc/"ui/src/parts/mainMenu/panels/MorePanel.tsx", '''  { key: EMenuItem.Updates, label: "Check for Updates", hint: "See what's new and update the game" },''', "")

# Keep adjustable render resolution, FPS, aspect ratio and VSync. The Xbox
# CoreWindow and D3D12 backend are fixed by the host.
edit(src / "ui/bridge/values/settings.cpp", "if (option.target == MenuTarget::Native)",
     """if (option.target == MenuTarget::Native ||
                option.valueAddress() == &Config::display.window_mode.value ||
                option.valueAddress() == &Config::display.backend.value ||
                option.valueAddress() == &Config::updater.auto_check.value)""")

# Offer a controller action to capture the offscreen game texture. The renderer
# reads it before the overlay is composited onto the separate swapchain target.
ui = pc / "ui/src"
shots = src / "ui/bridge/modules/screenshot.cpp"
edit(shots, '                on("screenshot/delete", &Screenshot::remove);',
     '''                on("screenshot/delete", &Screenshot::remove);
                on("screenshot/capture", &Screenshot::capture);''')
edit(shots, '            static void remove(const Json &message) {',
     '''            static void capture(const Json &) {
                screenshots::capture();
            }

            static void remove(const Json &message) {''')
bridge = ui / "types/bridge.ts"
edit(bridge, '  ScreenshotDelete = "screenshot/delete",', '''  ScreenshotCapture = "screenshot/capture",
  ScreenshotDelete = "screenshot/delete",''')
edit(bridge, '  | { type: EDispatchType.ScreenshotDelete; file: string }',
     '''  | { type: EDispatchType.ScreenshotCapture }
  | { type: EDispatchType.ScreenshotDelete; file: string }''')
gallery = ui / "parts/screenshots/ScreenshotGallery.tsx"
empty = ui / "parts/screenshots/EmptyScreenshots.tsx"
for file in (gallery, empty):
    edit(file, 'label: "Open Folder"', 'label: "Capture"')
edit(empty, "Press F12 or Print Screen while playing to capture a screenshot",
     "Press A to capture the game. Find saved images in Xbox Device Portal.")
edit(gallery, "EDispatchType, ESystemTarget", "EDispatchType")
edit(gallery, '''    bridge.dispatch({ type: EDispatchType.SystemOpen, target: ESystemTarget.Screenshots });
    showToast("Opened the screenshots folder");''', '''    bridge.dispatch({ type: EDispatchType.ScreenshotCapture });
    showToast("Screenshot requested");''')

# Desktop folder launches do not exist in an AppContainer.
for file, title in (
    ("hooks/mods/useModCommands.ts", "mods"),
    ("hooks/texturePacks/useTexturePackCommands.ts", "texture packs"),
    ("parts/themes/ThemesTab.tsx", "themes"),
    ("screens/saves/Saves.tsx", "saves"),
):
    edit(ui / file, f'Opened the {title} folder', f'Use Xbox Device Portal to manage {title} in LocalState')
for file, label in (
    ("parts/mods/ModsHead.tsx", "Open Mods Folder"),
    ("parts/mods/list/InstalledList.tsx", "Open Mods Folder"),
    ("parts/saves/fileTools.ts", "Open Folder"),
    ("parts/saves/EmptySaves.tsx", "Open Folder"),
    ("parts/themes/ThemesTab.tsx", "Open Themes Folder"),
    ("parts/texturePacks/PacksEmpty.tsx", "Open Folder"),
    ("parts/texturePacks/PacksTab.tsx", "Open Packs Folder"),
):
    edit(ui / file, f'"{label}"', '"Folder Help"')
commands = ui / "hooks/mods/useModCommands.ts"
for line in ('import { ERoute } from "@/types/router";', 'import { useRouter } from "@/router/routerContext";', '  const router = useRouter();'):
    edit(commands, line, '')
edit(commands, 'router.replace(ERoute.ModBrowser);', 'showToast("Online mod downloads are unavailable on Xbox");')
edit(ui / "parts/mods/ModsHead.tsx", '"Browse Mods"', '"Mod Downloads"')
edit(ui / "parts/mods/list/InstalledList.tsx", 'Drop mods into the mods folder and they will show up here.',
     'Use the launch menu for Randomizer. Desktop code mods are unavailable on Xbox.')

# The overlay host sleeps until View. Creact runs frame callbacks after
# attaching the bridge, before it delivers queued menu/open events. Commit
# the initial router in that slot even on a slow first frame.
entry = ui / "main.tsx"
edit(entry, 'import { createRoot } from "@getcreact/creact";',
     '''import { createRoot } from "@getcreact/creact";
import { flushSync } from "@getcreact/creact/react-dom";''')
edit(entry, 'createRoot().render(<App />);',
     '''const root = createRoot();
requestAnimationFrame(() => flushSync(() => root.render(<App />)));''')

# Count actual frame intervals across a half-second window. Averaging inverse
# frame times overstates throughput when fast and slow frames alternate.
edit(pc / "include/cr/ui/overlay.hpp", """        float fps_ = 0.0f;
        float fpsTimer_ = 0.0f;""", """        std::uint64_t fpsStartNs_ = 0;
        unsigned fpsFrames_ = 0;""")
edit(src / "ui/overlay.cpp", """        if (dt > 0.0f) {
            const float instant = 1.0f / dt;
            fps_ = fps_ == 0.0f ? instant : fps_ + (instant - fps_) * 0.1f;
        }

        if (::Config::display.fps_counter.value && phase() == Phase::Game) {
            fpsTimer_ += dt;
            if (fpsTimer_ >= 0.25f) {
                fpsTimer_ = 0.0f;
                const int rounded = static_cast<int>(std::round(fps_));""",
     """        if (!::Config::display.fps_counter.value || phase() != Phase::Game) {
            fpsStartNs_ = 0;
            fpsFrames_ = 0;
            lastPushedFps_ = -1;
        } else {
            const auto now = SDL_GetTicksNS();
            if (!fpsStartNs_) {
                fpsStartNs_ = now;
            } else {
                ++fpsFrames_;
            }
            const auto elapsed = now - fpsStartNs_;
            if (elapsed >= 500000000ULL) {
                const int rounded = static_cast<int>(std::round(1.0e9 * fpsFrames_ / elapsed));
                fpsFrames_ = 0;
                fpsStartNs_ = now;""")
