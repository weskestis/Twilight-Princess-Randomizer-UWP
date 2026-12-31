#pragma once

#include <filesystem>

namespace cr::uwp {
    const std::filesystem::path& localFolder();
    const std::filesystem::path& packageFolder();
    bool prepareFolders() noexcept;
}
