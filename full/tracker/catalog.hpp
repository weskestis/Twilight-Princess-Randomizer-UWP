#pragma once
#include <string>
#include <vector>

namespace randomizer { class Randomizer; }
void cr_tracker_init(randomizer::Randomizer& engine);

namespace crtracker {
struct Location {
    std::string name;
    bool obtained;
};
struct Region {
    std::string label;
    std::vector<Location> checks;
    int done = 0;
};
struct Snapshot {
    std::string hash;
    std::vector<Region> regions;
    int done = 0;
    int total = 0;
};
bool enabled() noexcept;
Snapshot snapshot();
}
