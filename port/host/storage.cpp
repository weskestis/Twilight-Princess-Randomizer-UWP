// Separate C++/WinRT translation unit. Avoid pulling the game's low-level
// macros and legacy precompiled headers into the Windows SDK projection.
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Display.Core.h>
#include <winrt/Windows.Storage.h>
#include <winrt/Windows.ApplicationModel.h>
#include <cstdio>
#include "storage.hpp"

namespace cr::uwp {
    namespace fs = std::filesystem;

    const fs::path& localFolder() {
        static const fs::path path(winrt::Windows::Storage::ApplicationData::Current().LocalFolder().Path().c_str());
        return path;
    }

    const fs::path& packageFolder() {
        static const fs::path path(winrt::Windows::ApplicationModel::Package::Current().InstalledLocation().Path().c_str());
        return path;
    }

    static void logDisplayMode() noexcept {
        try {
            auto display = winrt::Windows::Graphics::Display::Core::HdmiDisplayInformation::GetForCurrentView();
            if (display) {
                if (auto mode = display.GetCurrentDisplayMode()) {
                    std::fprintf(stderr, "Xbox HDMI at startup: %u x %u, %.3f Hz\n",
                        mode.ResolutionWidthInRawPixels(), mode.ResolutionHeightInRawPixels(), mode.RefreshRate());
                    return;
                }
            }
        } catch (...) {
            // HDMI information is optional, for example on a desktop test host.
        }
        std::fprintf(stderr, "Xbox HDMI mode unavailable\n");
    }

    bool prepareFolders() noexcept {
        try {
            const auto& root = localFolder();
            if (root.empty() || !root.is_absolute()) return false;
            fs::create_directories(root / L"logs");
            FILE* log = nullptr;
            if (_wfreopen_s(&log, (root / L"logs" / L"boot.log").c_str(), L"wb", stderr) != 0)
                return false;
            std::setvbuf(stderr, nullptr, _IONBF, 0);
            std::fprintf(stderr, "Courage Reborn | Xbox UWP | starting\n");
            logDisplayMode();
            if (_wfreopen_s(&log, (root / L"logs" / L"console.log").c_str(), L"wb", stdout) == 0)
                std::setvbuf(stdout, nullptr, _IONBF, 0);
            if (!packageFolder().is_absolute()) return false;
            for (auto name : {L"Games", L"saves", L"shader_cache"}) fs::create_directories(root / name);
            return true;
        } catch (const winrt::hresult_error& error) {
            std::fprintf(stderr, "Could not open UWP application folders (HRESULT 0x%08x)\n",
                         static_cast<unsigned>(error.code().value));
        } catch (const std::exception& error) {
            std::fprintf(stderr, "Could not initialize application folders: %s\n", error.what());
        } catch (...) {
            std::fprintf(stderr, "Could not initialize application folders\n");
        }
        return false;
    }
}
