#pragma once
#include <filesystem>
#include <memory>
#include <string>

namespace crtracker { struct Panel; }
namespace randomizer { class Randomizer; }

// Game thread only. The settings surface shares the tracker's SDL compositor.
// Set hash to resume a known seed, or history to open the saved seed list.
enum class SetupInput { None, Up, Down, Left, Right, A, B, X, Y, Prev, Next, PageUp, PageDown, Play };
enum class SetupState { Open, Ready, Leave };
bool cr_settings_open(const std::filesystem::path& base, const std::string& hash = {}, bool history = false);
SetupState cr_settings_step(SetupInput input);
std::shared_ptr<const crtracker::Panel> cr_settings_picture();
std::unique_ptr<randomizer::Randomizer> cr_settings_take();
void cr_settings_close();
// Wait only at game shutdown, before generator caches are destroyed.
void cr_settings_shutdown();

#include <utility>
#include <vector>
std::shared_ptr<const crtracker::Panel> cr_gate_picture(
    const std::string& title, const std::string& subtitle,
    const std::vector<std::pair<std::string, std::string>>& rows,
    int cursor, const std::string& note);
