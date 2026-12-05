#pragma once

#include <filesystem>
#include <fstream>
#include <optional>
#include <string>

namespace zelda_hub {

// Apply the choice only after the native mode has registered. The initial disc
// picker may run before mods_init and must leave the request for the next menu.
template<class RegisteredModes>
std::optional<std::string> takeMode(const std::filesystem::path& directory, const RegisteredModes& modes) {
    const auto path = directory / "zelda-hub-mode.txt";
    std::ifstream input(path, std::ios::binary);
    if (!input) return {};
    char bytes[28]{};
    input.read(bytes, sizeof(bytes));
    if (input.gcount() == sizeof(bytes) || input.bad()) return {};
    std::string choice(bytes, static_cast<size_t>(input.gcount()));
    input.close();
    if (choice.rfind("\xef\xbb\xbf", 0) == 0) choice.erase(0, 3);
    while (!choice.empty() && (choice.back() == '\r' || choice.back() == '\n')) choice.pop_back();
    std::string id;
    if (choice == "regular") id = "vanilla";
    else if (choice == "randomizer") id = "randomizer_dev.twilitrealm.randomizer";
    else if (choice == "solo" || choice == "online") id = "archipelago_com.noahsmaximum.dusklight_archipelago";
    else return {};
    if (modes.find(id) == modes.end()) return {};
    std::error_code error;
    if (!std::filesystem::remove(path, error)) return {};
    return id;
}
}
