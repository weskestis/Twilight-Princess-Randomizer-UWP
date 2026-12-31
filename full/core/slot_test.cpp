// Builds without a game image. Exercise the same slot record used by the hooks.
#include "slot.hpp"
#include <array>
#include <cassert>
#include <cstdio>
int main(){
    std::array<unsigned char,82> raw{};
    raw.fill(0xa5);
    auto* reserve=raw.data()+1;
    assert(!crslot::tagged(reserve));
    for(unsigned length=1;length<=80;++length){
        for(unsigned first=0;first<64;++first){
            std::string seed;
            for(unsigned i=0;i<length;++i)seed+=crslot::alphabet[(first+i*7)%64];
            assert(crslot::write(reserve,seed.c_str()));
            auto copy=raw;
            assert(crslot::tagged(reserve) && crslot::read(copy.data()+1)==seed);
            for(unsigned i=0;i<9;++i)assert(raw[i]==0xa5);
            assert(raw[81]==0xa5);
            assert(!crslot::write(reserve,"../Bad") && raw==copy);
            assert(!crslot::write(reserve,std::string(81,'x').c_str()) && raw==copy);
            copy[16]^=1;
            assert(crslot::tagged(copy.data()+1) && crslot::read(copy.data()+1).empty());
            assert(crslot::write(reserve,nullptr) && !crslot::tagged(reserve));
        }
    }
    std::puts("5120 seed records passed. Sky Book and adjacent bytes unchanged.");
}
