#pragma once
#include <array>
#include <cstring>
#include <string>
#include <string_view>

// dSv_save_c::reserve is copied with the quest log and covered by the game
// checksum. Bytes 0..7 already carry the Sky Book. Bytes 8..79 are reserved
// here for the versioned seed identifier. No pointers, offsets or new sectors.
namespace crslot {
inline constexpr std::string_view alphabet =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -";
inline constexpr unsigned char signature[]={'C','R','S','E','E','D'};
inline bool tagged(const unsigned char* data) {
    return data && !std::memcmp(data+8,signature,sizeof(signature));
}
inline bool valid(std::string_view id) {
    return !id.empty() && id.size()<=80 && id.find_first_not_of(alphabet)==std::string_view::npos;
}
inline bool write(unsigned char* data,const char* hash) {
    if(!data)return false;
    if(!hash){std::memset(data+8,0,72);return true;}
    std::string_view id(hash);
    if(!valid(id))return false;
    std::array<unsigned char,72> tag{};
    std::memcpy(tag.data(),signature,sizeof(signature));
    tag[6]=1;
    tag[7]=static_cast<unsigned char>(id.size());
    tag[8]=static_cast<unsigned char>(~tag[7]);
    // Four characters from the generator's 64-symbol alphabet fit in three
    // bytes. This accommodates even the longest supported profile name.
    for(size_t i=0;i<id.size();++i){
        const size_t b=6*i;
        unsigned v=static_cast<unsigned>(alphabet.find(id[i]))<<(b%8);
        tag[12+b/8]|=static_cast<unsigned char>(v);
        if(b%8>2)tag[13+b/8]|=static_cast<unsigned char>(v>>8);
    }
    std::memcpy(data+8,tag.data(),tag.size());
    return true;
}
inline std::string read(const unsigned char* data) {
    if(!tagged(data))return {};
    auto tag=data+8;
    if(tag[6]!=1 || !tag[7] || tag[7]>80 || (tag[7]^tag[8])!=255)return {};
    std::string id;
    id.reserve(tag[7]);
    for(size_t i=0;i<tag[7];++i){
        const size_t b=6*i;
        unsigned v=tag[12+b/8];
        if(b%8>2)v|=static_cast<unsigned>(tag[13+b/8])<<8;
        id+=alphabet[(v>>(b%8))&63u];
    }
    return id;
}
}
