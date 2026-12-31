#pragma once
#include "generator/randomizer.hpp"
#include "generator/logic/item_pool.hpp"
#include "generator/logic/entrance_shuffle.hpp"
#include "generator/seedgen/seed.hpp"
#include "generator/utility/yaml.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <future>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

namespace courage::setup {
namespace fs = std::filesystem;
using Config = randomizer::seedgen::config::Config;
using Engine = randomizer::Randomizer;
using std::string;
using std::to_string;
using std::vector;
using std::runtime_error;

inline void check(bool test, const string& msg) {
    if (!test) throw runtime_error(msg);
}
inline string read(const fs::path& file, size_t limit=262144) {
    check(fs::is_regular_file(fs::symlink_status(file)) && fs::file_size(file)<=limit,
          "Check " + file.filename().string() + ". The file is missing or too large.");
    std::ifstream f(file, std::ios::binary);
    check(f.good(), "Could not open " + file.filename().string());
    string text(std::istreambuf_iterator<char>(f), {});
    check(!f.bad(), "Read failed");
    return text;
}
inline void write(const fs::path& file, const string& text) {
    const fs::path tmp=file.parent_path()/(file.filename().string()+".pending");
    std::ofstream f;
    f.exceptions(std::ios::failbit|std::ios::badbit);
    f.open(tmp, std::ios::binary|std::ios::trunc);
    f << text;
    f.close();
    fs::rename(tmp,file);
}
inline string firstLine(const fs::path& path) {
    string str=read(path,8192);
    str=str.substr(0,str.find_first_of("\n\r"));
    check(!str.empty(),"The input file is empty.");
    return str;
}
inline bool safeHash(const string& s) {
    return !s.empty() && s.size()<=80 &&
           s.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -")==string::npos;
}
inline int step(int n, int delta, int count) {
    return ((n+delta)%count+count)%count;
}
inline const auto& limits() { return randomizer::logic::item_pool::GetValidStartingInventoryItems(); }
inline const auto& poolTypes() { return randomizer::logic::entrance_shuffle::GetPossibleMixedPoolTypes(); }
inline const auto& locations() {
    // Use the same exclusions as the official Excluded Locations tab.
    static const std::set<string> result=[] {
        std::set<string> names;
        auto nodes=LOAD_EMBED_YAML(RANDO_DATA_PATH "locations.yaml");
        for (auto entry:nodes) {
            auto name=entry["Name"].as<string>();
            bool skip=false;
            for (auto cat:entry["Categories"]) skip |= cat.as<string>()=="Warp Portal";
            auto meta=entry["Metadata"];
            if(meta.IsMap()) for(auto pair:meta) skip |= pair.first.as<string>()=="Warp Portal";
            for(const char* key:{"Renados Letter","Telma Invoice","Wooden Statue","Ilia Charm",
                                 "Defeat Ganondorf","Twilit Insect","Twilit Bloat","Hint"})
                skip |= name.find(key)!=string::npos;
            if(!skip) names.insert(name);
        }
        return names;
    }();
    return result;
}
struct Profile {
    Config cfg;
    bool spoiler=true, plando=false;
    string plan;
    auto& options() { return cfg.GetSettings().GetMap(); }
    auto& inventory() { return cfg.GetSettings().GetModifiableStartingInventory(); }
    auto& excluded() { return cfg.GetSettings().GetModifiableExcludedLocations(); }
    auto& pools() { return cfg.GetSettings().GetModifiableMixedEntrancePools(); }
    void roll() { cfg.SetSeed(randomizer::seedgen::seed::GenerateSeed()); }
    void validate() {
        auto name=cfg.GetSeed();
        check(!name.empty() && name.size()<=120 && std::none_of(name.begin(),name.end(),
              [](unsigned char c){return c<32 || c==127;}), "Use 1 to 120 bytes of printable seed text.");
        for(auto& [key,count]:inventory())
            check(limits().contains(key) && count>0 && count<=limits().at(key),"Invalid starting quantity for " + key);
        for(auto& key:excluded()) check(locations().contains(key),"Unavailable exclusion: " + key);
        check(pools().size()<=5,"Choose at most five entrance pools.");
        std::set<string> used;
        for(auto& group:pools()) for(auto& key:group)
            check(poolTypes().contains(key) && used.insert(key).second,"Invalid entrance pool for " + key);
        if(plando) check(!plan.empty() && plan.size()<=1048576,"Supply a plando.yaml of up to 1 MiB.");
    }
    // Match upstream config_store.cpp. The world applies further generation-time conflict rules.
    string force() {
        auto& m=options();
        auto enabled=[&](const string& name){ return m.at("Randomize "+name)!="Off"; };
        bool cave=enabled("Cave Entrances"), over=enabled("Overworld Entrances");
        bool er=cave||over||enabled("Boss Entrances")||enabled("Grotto Entrances")||
            enabled("Interior Entrances")||enabled("Dungeon Entrances")||enabled("Starting Spawn");
        string changed;
        auto on=[&](const char* key) {
            if(m.at(key)=="On")return;
            m.at(key).SetCurrentOption("On");
            if(!changed.empty())changed+=", ";
            changed+=key;
        };
        if(er||m.at("Starting Form")=="Wolf")on("Skip Prologue");
        if(cave||over)on("Faron Twilight Cleared");
        if(over){on("Eldin Twilight Cleared");on("Lanayru Twilight Cleared");}
        if(er)on("Skip Midna's Desperate Hour");
        return changed;
    }
    YAML::Node settings() {
        auto n=cfg.SettingsToYaml();
        n["Plandomizer"]=plando;
        n["Generate Spoiler Log"]=spoiler;
        return n;
    }
    // Snapshots are self-contained, including the plando bytes used in the official hash.
    // Never follow a plando path supplied by an imported profile.
    string snapshot() {
        YAML::Node doc;
        doc["Version"]="1.0.6";
        doc["Settings"]=settings();
        doc["Preferences"]=cfg.PreferencesToYaml();
        if (plando) doc["Plan"]=plan;
        return YAML::Dump(doc);
    }
    static Profile load(const fs::path& path) {
        auto doc=YAML::Load(read(path,4*1024*1024));
        check(doc["Version"].as<string>()=="1.0.6","Choose a Randomizer 1.0.6 profile.");
        Profile next;
        auto data=doc["Settings"];
        auto pref=doc["Preferences"];
        next.cfg.SetSeed(data["Seed"].as<string>());
        next.spoiler=data["Generate Spoiler Log"].as<bool>();
        next.plando=data["Plandomizer"].as<bool>();
        if(next.plando)next.plan=doc["Plan"].as<string>();
        for(auto& [name,opt]:next.options()) {
            auto node=opt.GetInfo()->GetType()==randomizer::seedgen::settings::PREFERENCE?pref[name]:data[name];
            opt.SetCurrentOption(node.as<string>());
        }
        next.inventory()=data["Starting Inventory"].as<std::map<string,int>>();
        for(const auto& key:data["Excluded Locations"]) next.excluded().insert(key.as<string>());
        next.pools()=data["Mixed Entrance Pools"].as<std::list<std::list<string>>>();
        next.validate();
        return next;
    }
    void permalink(const string& code) {
        Config fresh;
        if(auto why=fresh.LoadFromPermalink(code))throw runtime_error(*why);
        Profile next;
        next.cfg=std::move(fresh);
        next.validate();
        *this=std::move(next);
    }
    void prepare(const fs::path& base) {
        validate();
        auto prefs=cfg.PreferencesToYaml();
        if(plando) {
            auto target=base/"selected-plan.yaml";
            write(target,plan);
            prefs["Plandomizer Path"]=target.generic_string();
        } else prefs["Plandomizer Path"]="";
        write(base/"settings.yaml",YAML::Dump(settings()));
        write(base/"preferences.yaml",YAML::Dump(prefs));
    }
    string generate(const fs::path& base, Engine& engine, const string& expected={}) {
        check(base.is_absolute(),"The seed directory must be absolute.");
        fs::create_directories(base);
        force();
        prepare(base);
        // Generate() appends worlds and caches both the hash and the permalink.
        // Rebuild in place on a retry so World::Randomizer pointers stay valid.
        engine=Engine(base);
        auto& actual=engine.GetConfig();
        actual.LoadFromFile(engine.GetConfigPath(),engine.GetPrefPath(),false,false);
        check(actual.IsGeneratingSpoilerLog()==spoiler,"This build cannot honor the spoiler option.");
        check(actual.GetPermalink()==cfg.GetPermalink(),"Settings changed while loading. Try another profile.");
        check(randomizer::seedgen::config::SeedRNG(actual,true,false)==0,"Could not load the plando file.");
        auto hash=actual.GetHash();
        check(safeHash(hash) && (expected.empty()||expected==hash),
              "This profile no longer matches its save. Pick a different seed.");
        auto dest=engine.GetSeedOutputPath();
        auto record=dest/"courage-profile.yaml";
        const bool known=fs::exists(record);
        check(expected.empty() || known,"Saved profile is missing. Restore its folder to use this file.");
        if(known) {
            auto old=load(record);
            check(old.cfg.GetPermalink()==cfg.GetPermalink() && old.spoiler==spoiler &&
                  old.plando==plando && (!plando||old.plan==plan),"This hash belongs to another seed. Roll again.");
        }
        // Evaluate from the same fresh state as the official entry point.
        engine=Engine(base);
        if (auto failure=engine.Generate())throw runtime_error(*failure);
        check(engine.GetWorld() && engine.GetConfig().GetHash(false)==hash &&
              !engine.GetWorld()->GetAllLocations().empty(),"The generator returned an incomplete world.");
        fs::create_directories(dest);
        // Never replace an existing seed profile, even when reopening an
        // older Xbox build's save. Its original settings remain authoritative.
        if(!known) write(record,snapshot());
        write(dest/"permalink.txt",engine.GetConfig().GetPermalink()+"\n");
        write(base/"latest.yaml",snapshot());
        return hash;
    }
};
} // namespace courage::setup
