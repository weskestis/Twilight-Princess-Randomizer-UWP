#include "cr/platform/impl/platform_desktop.hpp"
#include "cr/platform/platform_factory.hpp"
#include "cr/core/paths.hpp"
#include "cr/boot/assets/asset_factory.hpp"
#include "cr/boot/assets/iasset_source.hpp"
#include "cr/core/config/config.hpp"
#include "cr/uwp/storage.hpp"

#include <SDL3/SDL.h>
#include <cstdio>

namespace cr::platform {
    namespace {
        class PlatformUWP final : public impl::PlatformDesktop {
        public:
            void Shutdown() override { SDL_Quit(); }
            std::string GetName() const override { return "Xbox UWP"; }
            const char* GetDefaultGpuDriver() const override { return "direct3d12"; }
            bool SupportsProcessRelaunch() const override { return false; }
            bool SupportsOpenGLBackend() const override { return false; }
            bool ShowSimpleMessageBox(MessageBoxFlags flags, const char* title,
                                      const char* message, void* window) override {
                std::fprintf(stderr, "%s: %s\n", title, message);
                return PlatformDesktop::ShowSimpleMessageBox(flags, title, message, window);
            }
        protected:
            void InstallCrashHandler() override {}
            void InstallEmergencyExit() override {}
        };
    }
    std::unique_ptr<IPlatform> CreatePlatform() {
        return std::make_unique<PlatformUWP>();
    }
}

namespace cr::boot::assets {
    namespace {
        class LocalDisc final : public IAssetSource {
        public:
            bool EnsureDataDirectory() override {
                return Paths::DirectoryExists(uwp::localFolder());
            }
            bool AcquireDiscImage(std::string& out) override {
                out = Config::paths.disc_path.value;
                return !out.empty() && Paths::FileExists(out);
            }
        };
    }

    std::unique_ptr<IAssetSource> CreateAssetSource(cr::platform::IPlatform&) {
        return std::make_unique<LocalDisc>();
    }
}
