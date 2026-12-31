"""Install the UWP host into a fresh checkout at 0231aaf9041d5678ad2291be075773fc04e3794e."""
from pathlib import Path
import shutil
import sys

src = Path(sys.argv[1]).resolve() / "pc"
host = Path(__file__).resolve().parent / "host"
if not (src / "src/main_pc.cpp").is_file():
    raise SystemExit("Expected Courage-Reborn repository root containing pc/src/main_pc.cpp")


def edit(path, before, after, count=1):
    file = src / path
    text = file.read_text(encoding='utf-8')
    if text.count(before) != count:
        raise RuntimeError(f'Unexpected source in {path}: {before[:75]!r}')
    file.write_text(text.replace(before, after), encoding='utf-8')


def span(path, begin, end, replacement):
    text = (src / path).read_text(encoding='utf-8')
    start = text.index(begin)
    stop = text.index(end, start)
    edit(path, text[start:stop], replacement)


headers = src / "include/cr/uwp"
headers.mkdir(exist_ok=True, parents=True)
for name in ["discs.hpp", "storage.hpp"]:
    shutil.copyfile(host / name, headers / name)
shutil.copyfile(host / 'storage.cpp', headers / 'storage.cpp')
# Source is globbed by pc/cmake/modules/port.cmake.
shutil.copyfile(host / 'platform_uwp.cpp', src / 'src/platform/impl/platform_uwp.cpp')
with (src / 'cmake/modules/port.cmake').open('a', encoding='utf-8') as f:
    f.write(r"""
if(NOT WINDOWS_STORE OR NOT CR_UI_CREACT OR PC_MOD)
    message(FATAL_ERROR "UWP host requires WindowsStore with Creact enabled and desktop code mods disabled")
endif()
# Reuse the shared SDL platform, game input and original game menus. No
# command-line parser, desktop file picker, Win32 exception or process APIs.
list(FILTER PORT_SOURCES EXCLUDE REGEX "/(platform_windows|platform_factory|asset_source_desktop|asset_factory|system_facts|arguments)[.]cpp$")
""")
defs = 'cmake/setup/compile_defs.cmake'
edit(defs, 'target_compile_definitions(courage PRIVATE CR_PLATFORM_WINDOWS=1)',
     '''target_compile_definitions(courage PRIVATE CR_PLATFORM_UWP=1)
    add_library(cr_uwp_storage STATIC "${CMAKE_CURRENT_SOURCE_DIR}/include/cr/uwp/storage.cpp")
    target_compile_options(cr_uwp_storage PRIVATE /EHsc /permissive- /Zc:__cplusplus)
    target_link_libraries(courage PRIVATE cr_uwp_storage WindowsApp.lib runtimeobject.lib)''')
edit('src/platform/common/process.cpp', '#if defined(_WIN32)', '#if defined(_WIN32) && !defined(CR_PLATFORM_UWP)', 2)
span('src/platform/common/privacy.cpp', '            wchar_t wide[512];',
     '#elif !defined(__SWITCH__)', '            // UWP has no desktop user-profile path.\n')
span('src/platform/common/sdl.cpp', '    void dialogs::ShowOpenFileDialog', '\n}', '')
span('src/platform/impl/platform_desktop.cpp', '        std::signal(SIGINT,',
     '\n    }', '        // WinRT handles app lifetime on the CoreWindow thread.')
# Keep all data including config and memory cards under LocalState. Use the
# package directory for resource reads only, independent of the process CWD.
paths = 'src/core/paths.cpp'
edit(paths, '#include <rainfall/platform.h>', '#include "cr/uwp/storage.hpp"')
span(paths, 'const std::string& Paths::GetLaunchDir()', 'fs::path Paths::UserDirFolder',
     '''const std::string& Paths::GetLaunchDir() {
    static const auto path = WithTrailingSeparator(cr::uwp::packageFolder().string());
    return path;
}

const std::string& Paths::GetWriteDir() {
    static const auto path = WithTrailingSeparator(cr::uwp::localFolder().string());
    return path;
}

fs::path Paths::GetUserDir() {
    return cr::uwp::localFolder();
}

''')
edit('src/core/config/config.cpp', '#ifndef _WIN32\n        const std::string& writeDir',
     '#if defined(CR_PLATFORM_UWP) || !defined(_WIN32)\n        const std::string& writeDir')
# Avoid desktop console imports and per-file logger-name collisions at static
# initialization. Log via the existing synchronous ring and its file output.
log = 'include/cr/utility/log.hpp'
edit(log, '#include <spdlog/sinks/stdout_color_sinks.h>', '')
edit(log, '"file_logger", p.string(),', '"file_logger", (p / "game.log").string(),')
span(log, '#define CR_FILENAME_LOGGER() \\', '// DEBUG_LOG_*',
     '''#define CR_FILENAME_LOGGER() static auto logger = std::make_shared<spdlog::logger>(std::filesystem::path(__FILE__).filename().string(), cr::log_ring::sink())

''')

main = 'src/main_pc.cpp'
edit(main, '#if PLATFORM_IOS || PLATFORM_ANDROID\n#define SDL_MAIN_HANDLED',
     '''#include "cr/uwp/storage.hpp"
#include "cr/uwp/discs.hpp"
#include "cr/utility/log_ring.hpp"
#include "cr/boot/assets/dvd_provider.hpp"
#include <SDL3/SDL.h>
#if PLATFORM_IOS || PLATFORM_ANDROID || defined(CR_PLATFORM_UWP)
#define SDL_MAIN_HANDLED''')
# Use the existing GameCube mount and on-demand asset conversion pipeline.
# No dialog path can run, including when the disc folder is empty.
span(main, '    bool installGameData(', '    void runFrames(',
     '''    bool mountUserDisc(std::string& selected) {
        Config::paths.asset_source_mode.value = AssetSourceMode::ASSET_SOURCE_DISC_IMAGE;
        Config::paths.data_path.value.clear();
        Config::paths.disc_path.value.clear();
        Config::paths.save_folder.value = SAVES_FOLDERNAME;
        Config::paths.game_folder.value = GAME_FOLDERNAME;
        Config::paths.shader_cache.value = CACHE_FOLDERNAME;
        Config::paths.log_dumps.value = LOGS_FOLDERNAME;
        for (const auto& file : cr::uwp::discCandidates(cr::uwp::localFolder(), cr::uwp::packageFolder())) {
            try {
                auto path = file.string();
                std::fprintf(stderr, "Checking disc %s\\n", path.c_str());
                if (cr::assets::prepare(path) == cr::assets::Readiness::Ready) {
                    selected = std::move(path);
                    std::fprintf(stderr, "Disc mounted\\n");
                    return true;
                }
            } catch (const std::exception& e) {
                std::fprintf(stderr, "Disc rejected: %s\\n", e.what());
            }
            cr::assets::dvd::unmount();
        }
        return false;
    }

''')
span(main, '#if PLATFORM_ANDROID\nextern "C" int SDL_main', '#if CR_UI_CREACT\n    if (const std::string reportName',
     '''static int runGame(int argc, char** argv) {
    cr::log_ring::copyTo(cr::uwp::localFolder() / "logs" / "game-session.log");
    SDL_SetHint(SDL_HINT_JOYSTICK_WGI, "1");
    SDL_SetHint(SDL_HINT_WINRT_HANDLE_BACK_BUTTON, "1");
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "0");
    SDL_SetHint(SDL_HINT_GPU_DRIVER, "direct3d12");

''')
edit(main, '    cr::args::Config config = cr::args::parse(argc, argv);', '    cr::args::Config config{};')
edit(main, '        Config::input.resetDefaults();', '''        Config::input.resetDefaults();
        Config::display.width.value = 1920;
        Config::display.height.value = 1080;
        Config::display.window_mode.value = WindowMode::FULLSCREEN;
        Config::display.vsync.value = true;
        Config::display.backend.value = BackendChoice::SDL3_GPU;
        Config::game.creact_mode.value = CREACT_BOOT_SKIP;''')
span(main, '    if (config.backend.empty()) {', '    std::string shader_cache = ',
     '''    config.backend = "sdl3gpu";
    if (!mountUserDisc(config.disc_location)) {
        static constexpr char message[] =
            "No supported Twilight Princess GameCube disc was found. "
            "Upload your own ISO or RVZ to LocalState/Games in Xbox Device Portal, then relaunch. "
            "Details are in LocalState/logs/boot.log.";
        platform->ShowSimpleMessageBox(cr::platform::IPlatform::MessageBoxFlags::MSG_ERROR,
                                       GAME_TITLE, message, nullptr);
        platform->Shutdown();
        return 1;
    }
    std::fprintf(stderr, "Starting Rainfall and SDL GPU (D3D12)\\n");
''')
span(main, '    if (readiness == cr::assets::Readiness::NeedsDisc && !installGameData',
     '    std::string gameData = ', '')
edit(main, '    cr::input::Initialize();', '''    cr::input::Initialize();
    int gamepads = 0;
    SDL_free(SDL_GetGamepads(&gamepads));
    std::fprintf(stderr, "Game data ready. SDL gamepads: %d\\n", gamepads);''')
edit(main, '    run(argc, argv, platform);', '''    std::fprintf(stderr, "Starting game loop\\n");
    run(argc, argv, platform);
    cr::assets::dvd::unmount();''')
edit(main, '                tp_init(argc, argv);', '''                tp_init(argc, argv);
                std::fprintf(stderr, "Game initialization complete\\n");''')
edit(main, '    return main(__argc, __argv);', '''    static char appName[] = "CourageReborn";
    static char* args[] = {appName, nullptr};
    return SDL_RunApp(1, args, [](int argc, char** argv) -> int {
        if (!cr::uwp::prepareFolders()) return 1;
        try {
            return runGame(argc, argv);
        } catch (const std::exception& ex) {
            std::fprintf(stderr, "Startup error: %s\\n", ex.what());
        } catch (...) {
            std::fprintf(stderr, "Unexpected startup error\\n");
        }
        return 1;
    }, nullptr);''')
print('Installed Xbox UWP host, LocalState and package disc discovery, WinRT SDL startup')
