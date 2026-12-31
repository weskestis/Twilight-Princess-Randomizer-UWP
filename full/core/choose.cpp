#include "../../native/xbox/chooser.hpp"
#include "../settings/settings.hpp"
#include "../tracker/catalog.hpp"
#include "generator/randomizer.hpp"
#include <filesystem>
#include <memory>
#include <string>
#include <cstdio>

namespace cr::uwp { const std::filesystem::path& localFolder(); }
namespace {
std::unique_ptr<randomizer::Randomizer> engine;
std::string folder;
}
std::filesystem::path cr_data() { return cr::uwp::localFolder()/"DusklightCR"/"1.0.6"; }
std::filesystem::path cr_profile_path() { return cr::uwp::localFolder()/folder; }

extern void cr_prepare(randomizer::Randomizer&);
extern void cr_tracker_init(randomizer::Randomizer&);
int cr_start() {
    try {
        int mode=chooseMode();
        if(mode==0)return 1;
        if(mode!=1)return 0;
        auto base=cr_data();
        std::filesystem::create_directories(base);
        auto instance=std::make_unique<randomizer::Randomizer>(base);
        if(!cr_settings(base,*instance))return 0;
        const auto hash=instance->GetConfig().GetHash();
        if(hash.empty() || hash.size()>100 || hash.find_first_of("/\\:.")!=std::string::npos ||
           !instance->GetWorld())throw std::runtime_error("Invalid seed or missing world");
        folder="saves/dusklight-progress/"+hash;
        std::filesystem::create_directories(cr_profile_path());
        cr_prepare(*instance);
        cr_tracker_init(*instance);
        engine=std::move(instance);
        std::fprintf(stderr,"Courage Reborn with Randomizer 1.0.6, hash %s\n",hash.c_str());
        return 1;
    } catch(const std::exception& ex) {
        std::fprintf(stderr,"Randomizer startup failed: %s\n",ex.what());
    } catch(...) { std::fprintf(stderr,"Randomizer setup failed\n"); }
    return 0;
}
const char* cr_savepath() { return engine?folder.c_str():nullptr; }
