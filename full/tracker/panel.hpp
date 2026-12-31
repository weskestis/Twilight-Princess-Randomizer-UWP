#pragma once
#include "catalog.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string_view>

namespace crtracker {
constexpr int width = 1792, height = 1008, rows = 15;
enum class Filter { All, Remaining, Checked };
struct Position {
    int region = 0;
    int page = 0;
    Filter filter = Filter::All;
    int pages(const Region& r) const {
        const int size = int(r.checks.size());
        int n = filter == Filter::All ? size : filter == Filter::Remaining ? size - r.done : r.done;
        return (std::max)(1, (n + rows - 1) / rows);
    }
    void step(const Snapshot& snap, int regions, int pagesToMove, bool changeFilter) {
        const int count = int(snap.regions.size());
        if (!count) return;
        region = (region + regions + count) % count;
        if (changeFilter) filter = Filter((int(filter)+1)%3);
        if (changeFilter || regions) page = 0;
        const int total = pages(snap.regions.at(region));
        page = (page + pagesToMove + total) % total;
    }
};

using Color = std::uint32_t;
constexpr Color rgb(Color hex) {
    return 0xff000000u | ((hex & 255u)<<16) | (hex & 0xff00u) | ((hex>>16)&255u);
}
struct Panel {
    std::array<Color, width * height> pixels;
    void rect(int x, int y, int w, int h, Color color) {
        if (x<0 || y<0 || x+w>width || y+h>height || h<=0 || w<=0) return;
        for (int row=0; row<h; ++row) std::fill_n(&pixels[(y+row)*width+x], w, color);
    }
    // Seven rows, five bits per row. A small original bitmap alphabet keeps
    // the tracker independent of the game archives and of system fonts.
    static std::array<int,7> shape(char c) {
        if (c>='a' && c<='z') c -= ('a'-'A');
        switch(c) {
            case 'A':return {14,17,17,31,17,17,17};
            case 'B':return {30,17,17,30,17,17,30};
            case 'C':return {15,16,16,16,16,16,15};
            case 'D':return {30,17,17,17,17,17,30};
            case 'E':return {31,16,16,30,16,16,31};
            case 'F':return {31,16,16,30,16,16,16};
            case 'G':return {15,16,16,23,17,17,15};
            case 'H':return {17,17,17,31,17,17,17};
            case 'I':return {14,4,4,4,4,4,14};
            case 'J':return {7,2,2,2,2,18,12};
            case 'K':return {17,18,20,24,20,18,17};
            case 'L':return {16,16,16,16,16,16,31};
            case 'M':return {17,27,21,21,17,17,17};
            case 'N':return {17,25,25,21,19,19,17};
            case 'O':return {14,17,17,17,17,17,14};
            case 'P':return {30,17,17,30,16,16,16};
            case 'Q':return {14,17,17,17,21,18,13};
            case 'R':return {30,17,17,30,20,18,17};
            case 'S':return {15,16,16,14,1,1,30};
            case 'T':return {31,4,4,4,4,4,4};
            case 'U':return {17,17,17,17,17,17,14};
            case 'V':return {17,17,17,17,17,10,4};
            case 'W':return {17,17,17,21,21,27,17};
            case 'X':return {17,17,10,4,10,17,17};
            case 'Y':return {17,17,10,4,4,4,4};
            case 'Z':return {31,1,2,4,8,16,31};
            case '0':return {14,17,19,21,25,17,14};
            case '1':return {4,12,4,4,4,4,14};
            case '2':return {14,17,1,6,8,16,31};
            case '3':return {30,1,1,14,1,1,30};
            case '4':return {2,6,10,18,31,2,2};
            case '5':return {31,16,16,30,1,1,30};
            case '6':return {14,16,16,30,17,17,14};
            case '7':return {31,1,2,4,4,8,8};
            case '8':return {14,17,17,14,17,17,14};
            case '9':return {14,17,17,15,1,1,14};
            case '/':return {1,1,2,4,8,16,16};
            case '-':return {0,0,0,31,0,0,0};
            case 39:return {4,4,8,0,0,0,0};
            case '+':return {0,4,4,31,4,4,0};
            case '.':return {0,0,0,0,0,6,6};
            case ':':return {0,4,4,0,4,4,0};
            case '>':return {0,8,4,2,4,8,0};
            case '<':return {0,2,4,8,4,2,0};
            default: return {};
        }
    }
    void text(int x, int y, std::string_view s, Color color, int size = 3) {
        for (auto c : s) {
            auto glyph = shape(c);
            for (int i=0; i<7; i++) for (int j=0; j<5; j++) {
                if (glyph[i] & (16>>j)) rect(x+j*size,y+i*size,size,size,color);
            }
            x += size*6;
        }
    }
    void alignRight(int x, int y, std::string_view s, Color color, int size=3) {
        text(x-int(s.size())*size*6+size,y,s,color,size);
    }
    void draw(const Snapshot& snap, const Position& pos) {
        constexpr auto ink = rgb(0x0b1424), bright = rgb(0xf7f2df), pale = rgb(0xacc6ce);
        constexpr auto gold = rgb(0xf8c469), green = rgb(0x61e8b7), grey = rgb(0x839eac);
        constexpr auto line = rgb(0x2d4a5c), stripe = rgb(0x122337), card = rgb(0x101e31);
        pixels.fill(ink);
        const auto frac=[](int a, int b){return std::to_string(a)+"/"+std::to_string(b);};
        const auto& region=snap.regions.at(pos.region);
        const auto pageCount=pos.pages(region);
        text(90,64,"DUSKLIGHT",gold,5);
        text(389,64,"TRACKER",bright,5);
        auto seed="SEED  "+snap.hash.substr(0,52);
        alignRight(1702,71,seed,pale,seed.size()>44?2:3);
        rect(90,123,1612,5,line);
        if (snap.total) rect(90,123,1612*snap.done/snap.total,5,green);
        text(96,159,"REGIONS",pale);
        alignRight(546,159,frac(snap.done,snap.total),green);
        text(592,159,region.label,bright);
        alignRight(1458,159,pos.filter==Filter::All?"ALL CHECKS":
            pos.filter==Filter::Remaining?"REMAINING":"CHECKED",green);
        alignRight(1695,159,"PAGE "+frac(pos.page+1,pageCount),pale);
        rect(90,198,466,rows*43,card);
        rect(580,198,1122,rows*43,card);
        for (int i=0; i<int(snap.regions.size()); ++i) {
            const int y=198+i*43;
            auto& r=snap.regions[i];
            bool selected=pos.region==i;
            if (selected) {
                rect(90,y,466,43,gold);
                rect(90,y,6,43,bright);
            } else if (i%2) rect(90,y,466,43,stripe);
            text(103,y+11,r.label,selected?ink:bright);
            auto value=frac(r.done,int(r.checks.size()));
            alignRight(544,y+11,value,selected?ink:(r.done==int(r.checks.size())?green:pale));
        }
        int index=0, rendered=0;
        for (const auto& c : region.checks) {
            if ((pos.filter==Filter::Checked && !c.obtained) ||
                (pos.filter==Filter::Remaining && c.obtained)) continue;
            if (index++<pos.page*rows) continue;
            if (rendered==rows) break;
            const int y=198+rendered*43;
            if (rendered++%2) rect(580,y,1122,43,stripe);
            if (c.obtained) {
                for (int i=0;i<4;i++) rect(592+i*2,y+20+i*2,4,4,green);
                for (int i=0;i<8;i++) rect(599+i*2,y+25-i*2,4,4,green);
            } else {
                rect(594,y+13,18,18,pale);
                rect(597,y+16,12,12,card);
            }
            text(627,y+11,c.name,c.obtained?grey:bright,c.name.size()>59?2:3);
        }
        if (!rendered) text(623,233,pos.filter==Filter::Remaining?"REGION COMPLETE":
                pos.filter==Filter::Checked?"NO CHECKS COLLECTED":"NO CHECKS FOR THIS SEED",pale);
        rect(90,871,1612,2,line);
        text(90,907,"UP/DOWN",gold);
        text(234,907,"REGION",bright);
        text(438,907,"LEFT/RIGHT",gold);
        text(636,907,"PAGE",bright);
        text(823,907,"LB/RB",gold);
        text(931,907,"JUMP",bright);
        text(1120,907,"X",gold);
        text(1156,907,"FILTER",bright);
        text(1414,907,"B",gold);
        text(1450,907,"RESUME",bright);
    }
};
} // namespace crtracker
