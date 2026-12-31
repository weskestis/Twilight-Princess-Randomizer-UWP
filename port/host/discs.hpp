#pragma once

#include <algorithm>
#include <array>
#include <cctype>
#include <cstdio>
#include <filesystem>
#include <string>
#include <vector>

namespace cr::uwp {
    // Keep the priority order independent of directory enumeration order. A
    // local replacement should always win over the read-only packaged copy.
    inline std::vector<std::filesystem::path> discCandidates(
            const std::filesystem::path& local, const std::filesystem::path& installed) {
        namespace fs = std::filesystem;
        constexpr std::array extensions{".iso", ".gcm", ".rvz", ".wia", ".wbfs", ".ciso", ".gcz"};
        std::vector<fs::path> files;
        for (const auto& dir : {local / "Games", local, installed / "Games"}) {
            std::error_code ec;
            const auto first = files.size();
            fs::directory_iterator it(dir, ec);
            for (; !ec && it != fs::directory_iterator(); it.increment(ec)) {
                std::error_code fileError;
                if (!fs::is_regular_file(it->symlink_status(fileError)) || fileError) continue;
                auto ext = it->path().extension().string();
                std::transform(ext.begin(), ext.end(), ext.begin(),
                    [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
                if (std::find(extensions.begin(), extensions.end(), ext) != extensions.end()) {
                    files.push_back(it->path());
                }
            }
            if (ec && ec != std::errc::no_such_file_or_directory)
                std::fprintf(stderr, "Disc directory unavailable (error %d)\n", ec.value());
            std::sort(files.begin() + first, files.end());
        }
        return files;
    }
}
