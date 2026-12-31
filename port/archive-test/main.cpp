// Exercise the same in-memory converter as the disc provider with synthetic assets.
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
#include <windows.h>
#ifdef interface
#undef interface
#endif
#include "esfa/esfa.hpp"
#include "gcesfa/gcesfa.hpp"
#include "gcesfa/utils/error_utils.hpp"

using Bytes = std::vector<std::uint8_t>;

static void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

// One directory, one file. Pad to a 32-byte boundary as in a GameCube RARC.
static Bytes archive(const std::string& name, const Bytes& payload) {
    const unsigned strings = (unsigned(name.size()) + 6 + 3) & ~3u;
    const unsigned data = (0x64 + strings + 31) & ~31u;
    const unsigned length = (unsigned(payload.size()) + 31) & ~31u;
    Bytes b(data + length);
    auto word = [&](unsigned at, unsigned v) {
        for (int i = 0; i < 4; ++i) b[at+i] = std::uint8_t(v >> (24-8*i));
    };
    word(0, 0x52415243); word(4, unsigned(b.size())); word(8, 32);
    word(12, data-32); word(16, length); word(20, length);
    word(0x20, 1); word(0x24, 0x20); word(0x28, 1); word(0x2c, 0x30);
    word(0x30, strings); word(0x34, 0x44); word(0x38, 0x00010100);
    word(0x40, 0x524f4f54); word(0x48, 1);
    word(0x54, 0x01000005); word(0x5c, unsigned(payload.size()));
    word(0x64, 0x524f4f54);
    std::memcpy(&b[0x69], name.c_str(), name.size()+1);
    std::copy(payload.begin(), payload.end(), b.begin()+data);
    return b;
}

int main() try {
    const std::filesystem::path path("res/layout/main2d.arc");
    const std::string legacy("label_\x82\xa0.bti");
    std::cout << "Windows code page " << GetACP() << '\n';
    try {
        auto oldName = (path / legacy).string();
        std::cout << "Host accepted unescaped bytes, testing archive conversion directly\n";
    } catch (const std::system_error& e) {
        std::cout << "Original path conversion rejected legacy bytes: " << e.what() << '\n';
    }
    require(gcesfa::utils::EscapeName(legacy)=="label_%82%A0.bti", "Invalid path label");
    for (unsigned b=128; b<256; ++b) {
        std::string raw(1, static_cast<char>(b));
        auto safe = gcesfa::utils::EscapeName(raw);
        require(safe.size()==3 && safe[0]=='%' && !(path / safe).string().empty(), "Invalid byte escape");
    }
    esfa::interface::Registry registry;
    gcesfa::RegisterDefaultFormats(registry);
    Bytes texture(64); // Empty 8x8 I4 texture.
    texture[3]=8; texture[5]=8; texture[20]=1; texture[21]=1;
    texture[24]=1; texture[31]=32;
    const std::array<std::string,4> names = {"plain.bti",legacy,"\xE3\x81\x82.bti","\xFF.bti"};
    for (const auto& name: names) {
        for (bool nested: {false,true}) {
            auto data = archive(name, texture);
            if (nested) data = archive("folder_\x82\xA2.arc",data);
            const auto size = data.size();
            require(gcesfa::TryInMemorySwap(registry,path,data),"Unrecognized archive");
            require(data.size()==size, "Archive size changed");
            auto pos=std::search(data.begin(),data.end(),name.begin(),name.end(),
                [](std::uint8_t v, char c){return v==static_cast<std::uint8_t>(c);});
            require(pos!=data.end(),"Original name changed");
            require(data[size-62]==8 && data[size-61]==0 && data[size-60]==8 && data[size-59]==0,
                    "Nested texture was not converted to host byte order");
        }
    }
    std::cout << "Passed 8 synthetic menu archives and all 128 high bytes\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << "Archive check failed: " << e.what() << '\n';
    return 1;
}
