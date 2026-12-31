// Courage Reborn adaptation of TwilitRealm/dusklight-randomizer 1.0.6
// src/ui/tracker.cpp and buildTrackerTab in src/ui/rando_config.cpp.
// Preserve the official list order, group membership and metadata. Never
// enumerate shuffled rewards or ask the fill for the next location.
#include "catalog.hpp"
#include "generator/randomizer.hpp"
#include <algorithm>
#include <cstdio>
#include <unordered_set>
#include <utility>

bool isLocationMetadataObtained(const YAML::Node&, const std::string&);

namespace crtracker {
namespace {
struct Group {
    const char* label;
    std::vector<const char*> categories;
};
const Group groups[] = {
    {"Ordon", {"Ordona Province"}},
    {"Faron", {"Faron Province", "Faron Woods", "Hyrule Field - Faron Province", "Sacred Grove"}},
    {"Eldin", {"Eldin Province", "Hyrule Field - Eldin", "Hyrule Field - Eldin Province",
        "Eldin Lantern Cave", "Eldin Stockcave", "Death Mountain", "Kakariko Village", "Kakariko Graveyard"}},
    {"Lanayru", {"Lanayru Province", "Hyrule Field - Lanayru", "Hyrule Field - Lanayru Province",
        "Castle Town", "Fishing Hole", "Lake Hylia", "Lake Lantern Cave", "Upper Zoras River", "Zoras Domain"}},
    {"Gerudo Desert", {"Gerudo Desert", "Bulblin Camp", "Mirror Chamber", "Cave Of Ordeals"}},
    {"Snowpeak", {"Snowpeak Province", "Snowpeak"}},
    {"Forest Temple", {"Forest Temple"}},
    {"Goron Mines", {"Goron Mines"}},
    {"Lakebed Temple", {"Lakebed Temple"}},
    {"Arbiter's Grounds", {"Arbiters Grounds"}},
    {"Snowpeak Ruins", {"Snowpeak Ruins"}},
    {"Temple of Time", {"Temple of Time"}},
    {"City in the Sky", {"City in the Sky"}},
    {"Palace of Twilight", {"Palace of Twilight"}},
    {"Hyrule Castle", {"Hyrule Castle"}},
};
struct Entry {
    unsigned region;
    std::string name;
    YAML::Node metadata;
};
std::vector<Entry> entries;
std::string hashText;

void load(randomizer::Randomizer& engine) {
    entries.clear();
    auto* world = engine.GetWorld();
    if (!world) return;
    hashText = engine.GetConfig().GetHash(false);
    // Read the resolved settings from this generated world, not the last
    // settings edited by the user (which can still contain Random choices).
    auto on = [world](const char* n){ return world->Setting(n) == "On"; };
    bool bugs = on("Golden Bugs");
    bool sky = on("Sky Characters");
    bool gifts = on("Gifts From NPCs");
    bool shops = on("Shop Items");
    bool skills = on("Hidden Skills");
    bool hidden = on("Hidden Rupees");
    bool field = on("Freestanding Rupees");
    bool overworldPoes = world->Setting("Poe Souls").IsAnyOf("Overworld", "All");
    bool dungeonPoes = world->Setting("Poe Souls").IsAnyOf("Dungeon", "All");
    std::vector<Entry> result;
    auto data = LOAD_EMBED_YAML(RANDO_DATA_PATH "locations.yaml");
    for (const auto& record : data) {
        auto metadata = record["Metadata"];
        if (!metadata.IsMap()) continue;
        std::unordered_set<std::string> tags;
        for (const auto& tag : record["Categories"]) tags.insert(tag.as<std::string>());
        for (const auto& fieldNode : metadata) tags.insert(fieldNode.first.as<std::string>());
        if (tags.contains("Warp Portal") || tags.contains("Twilit Insect") ||
            (!bugs && tags.contains("Golden Bug")) || (!sky && tags.contains("Sky Character")) ||
            (!gifts && tags.contains("Npc")) || (!shops && tags.contains("Shop")) ||
            (!skills && tags.contains("Golden Wolf")) || (!hidden && tags.contains("Rupee - Hidden")) ||
            (!field && tags.contains("Rupee - Freestanding")) ||
            (!overworldPoes && tags.contains("Poe") && tags.contains("Overworld")) ||
            (!dungeonPoes && tags.contains("Poe") && tags.contains("Dungeon"))) continue;
        for (unsigned i = 0; i < std::size(groups); ++i) {
            auto& cats = groups[i].categories;
            if (std::any_of(cats.begin(), cats.end(), [&](const char* t) { return tags.contains(t); })) {
                result.push_back({i, record["Name"].as<std::string>(), metadata});
            }
        }
    }
    entries = std::move(result);
    std::fprintf(stderr, "Dusklight tracker ready, %zu checks in %zu regions\n",entries.size(),std::size(groups));
}
} // namespace

bool enabled() noexcept { return !entries.empty(); }

Snapshot snapshot() {
    Snapshot out;
    out.hash = hashText;
    for (const auto& region : groups) out.regions.push_back({region.label, {}, 0});
    // Runs only on the simulation thread with a valid save and active stage.
    // No memory or pointers from the game cross into the render thread.
    for (auto& entry : entries) {
        bool done = isLocationMetadataObtained(entry.metadata, entry.name);
        auto& region = out.regions.at(entry.region);
        region.checks.push_back({entry.name, done});
        region.done += int(done);
        out.done += int(done);
        ++out.total;
    }
    return out;
}
} // namespace crtracker

void cr_tracker_reset() {
    crtracker::entries.clear();
    crtracker::hashText.clear();
}

void cr_tracker_init(randomizer::Randomizer& engine) {
    cr_tracker_reset();
    try { crtracker::load(engine); }
    catch (const std::exception& e) { std::fprintf(stderr, "Tracker unavailable: %s\n",e.what()); }
}
