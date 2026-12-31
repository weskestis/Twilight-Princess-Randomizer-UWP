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
        return {{"phase", "idle"}, {"current", "0.3.6.0"}, {"canInstall", false},
                {"latest", nullptr}, {"updated", nullptr}, {"releases", Json::array()},
                {"error", ""}, {"received", 0}, {"total", 0}};
    }
    static Json reportState(const Json &) {
        return {{"phase", "idle"}, {"reportId", nullptr}, {"error", nullptr},
                {"folder", ""}, {"progress", 0}, {"crash", nullptr}};
    }
    static Json facts(const Json &) {
        return {{"available", false}, {"version", "0.3.6.0"}, {"system", "Xbox"},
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
