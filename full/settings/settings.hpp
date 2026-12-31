#pragma once
#include <filesystem>
namespace randomizer { class Randomizer; }
// Must be called on the UWP CoreWindow thread, before SDL sets up its swap chain.
// On success the original engine owns the selected, generated world and hash.
bool cr_settings(const std::filesystem::path& base, randomizer::Randomizer& engine);
