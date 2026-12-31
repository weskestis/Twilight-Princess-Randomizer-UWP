#pragma once

#include "../tracker/panel.hpp"
#include <stb_truetype.h>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <map>
#include <stdexcept>
#include <utility>

namespace cr::uwp { const std::filesystem::path& packageFolder(); }

// CPU raster on selection changes only. Match the installed Courage Reborn
// theme using its own Inter and Cinzel fonts and Creact's stb implementation.
namespace crui {
using crtracker::Panel;
using crtracker::rgb;
using crtracker::width;
using crtracker::height;
using Color = std::uint32_t;
constexpr Color ink=0x181510, card=0x29241b, bright=0xf8f2df, pale=0xc7bda4,
                gold=0xebcd82, mint=0xa1dfc9, line=0x675336, selected=0xe8d3a2;

struct Glyph {
    int x=0, y=0, w=0, h=0, advance=0;
    std::vector<unsigned char> coverage;
};
class Face {
    std::vector<unsigned char> bytes;
    stbtt_fontinfo face{};
    std::map<std::pair<int,int>, Glyph> cache;
    bool loaded=false;
public:
    explicit Face(const char* file) {
        try {
            auto path=cr::uwp::packageFolder()/"ui"/"default"/"fonts"/file;
            const auto n=std::filesystem::file_size(path);
            if(n<1024 || n>4*1024*1024)return;
            bytes.resize(static_cast<size_t>(n));
            std::ifstream f(path,std::ios::binary);
            if(!f.read(reinterpret_cast<char*>(bytes.data()),static_cast<std::streamsize>(n)))return;
            loaded=stbtt_InitFont(&face,bytes.data(),0)!=0;
        } catch(const std::exception&) {}
    }
    const Glyph& get(int px,int cp) {
        if(cache.size()>1800)cache.clear();
        auto [it,added]=cache.try_emplace(std::pair{px,cp});
        Glyph& g=it->second;
        if(!added)return g;
        if(loaded) {
            const float scale=stbtt_ScaleForMappingEmToPixels(&face,static_cast<float>(px));
            int advance=0, ls=0, right=0, bottom=0;
            stbtt_GetCodepointHMetrics(&face,cp,&advance,&ls);
            g.advance=static_cast<int>(std::lround(advance*scale));
            stbtt_GetCodepointBitmapBox(&face,cp,scale,scale,&g.x,&g.y,&right,&bottom);
            g.w=right-g.x;
            g.h=bottom-g.y;
            if(g.w>0 && g.h>0) {
                g.coverage.resize(g.w*g.h);
                stbtt_MakeCodepointBitmap(&face,g.coverage.data(),g.w,g.h,g.w,scale,scale,cp);
            }
        } else {
            // Recovery if the theme is unavailable. Underline lowercase in
            // the keyboard so case-sensitive seed names remain distinguishable.
            int k=std::max(2,px/11);
            auto bits=Panel::shape(cp<=127?static_cast<char>(cp):'-');
            g.w=5*k; g.h=9*k; g.y=-7*k; g.advance=6*k;
            g.coverage.resize(g.w*g.h);
            for(int y=0;y<7*k;++y)for(int x=0;x<g.w;++x)
                if(bits[y/k] & (16>>(x/k)))g.coverage[y*g.w+x]=255;
            if(cp>='a' && cp<='z')std::fill_n(g.coverage.begin()+8*k*g.w,g.w,255);
        }
        return g;
    }
};

// Input strings include user seed names and localized item names.
inline std::u32string decode(std::string_view s) {
    std::u32string out;
    for(size_t i=0;i<s.size() && out.size()<2048;) {
        unsigned c=static_cast<unsigned char>(s[i++]);
        if(c>=128) {
            int tail=c>=240?3:c>=224?2:c>=192?1:0;
            if(tail==0 || i+tail>s.size()) {out+=U'?';continue;}
            c&=(1U<<(6-tail))-1;
            while(tail--) {
                unsigned b=static_cast<unsigned char>(s[i]);
                if((b&192)!=128){c='?';break;}
                ++i;
                c=(c<<6)|(b&63);
            }
        }
        if(c>0x10ffff || (c>=0xd800 && c<0xe000))c='?';
        out+=static_cast<char32_t>(c<32?' ':c);
    }
    return out;
}
enum Style { Regular, Bold, Display };
enum Align { Left, Right, Center };
class Canvas {
    Panel& p;
    static Face& font(Style kind) {
        static Face bold("Inter-Bold.ttf"), regular("Inter-Medium.ttf"), display("CinzelDecorative-Black.ttf");
        return kind==Display ? display : kind==Bold ? bold : regular;
    }
    void stamp(int x,int y,const Glyph& g,Color paint) {
        x+=g.x;y+=g.y;
        if(x<0 || y<0 || x+g.w>width || y+g.h>height)return;
        Color fg=rgb(paint);
        for(int j=0;j<g.h;++j)for(int i=0;i<g.w;++i) {
            unsigned a=g.coverage[j*g.w+i];
            if(!a)continue;
            auto& pixel=p.pixels[(y+j)*width+x+i];
            if(a==255){pixel=fg;continue;}
            unsigned b=255-a;
            auto ch=[&](int n){return ((((fg>>n)&255u)*a+((pixel>>n)&255u)*b+127u)/255u)<<n;};
            pixel=0xff000000u|ch(0)|ch(8)|ch(16);
        }
    }
public:
    explicit Canvas(Panel& frame):p(frame) {}
    void box(int x,int y,int w,int h,Color color) {p.rect(x,y,w,h,rgb(color));}
    void diamond(int x,int y,int size,Color color) {
        for(int d=-size;d<=size;++d) {
            int r=size-std::abs(d);
            box(x-r,y+d,2*r+1,1,color);
        }
    }
    void lineAt(int x,int y,int w) {
        box(x,y,w,1,line);
        for(int at:{x,x+w-1})diamond(at,y,3,gold);
    }
    void background() {
        for(int y=0;y<height;++y) {
            unsigned d=static_cast<unsigned>(std::abs(y-265)/50);
            box(0,y,width,1,0x211d17-0x010101*d);
        }
        lineAt(94,154,1604);
        lineAt(94,879,1604);
    }
    void label(int x,int y,int w,int h,std::string_view value,Color paint,int px=27,
               Style style=Regular, Align align=Left,int maxLines=1) {
        if(value.empty())return;
        auto& face=font(style);
        auto text=decode(value);
        auto adv=[&](char32_t cp) { return face.get(px,static_cast<int>(cp)).advance; };
        struct Line {std::u32string chars;int len=0;};
        std::vector<Line> lines;
        size_t begin=0;
        while(begin<text.size() && int(lines.size())<maxLines) {
            size_t end=begin,space=begin;
            int len=0;
            while(end<text.size() && len+adv(text[end])<=w-4) {
                if(text[end]==U' ')space=end;
                len+=adv(text[end++]);
            }
            if(end<text.size() && space>begin && int(lines.size())+1<maxLines) {
                while(end>space)len-=adv(text[--end]);
            }
            if(end==begin)break;
            auto chars=text.substr(begin,end-begin);
            begin=end;
            while(begin<text.size() && text[begin]==U' ')++begin;
            if(begin<text.size() && int(lines.size())+1==maxLines) {
                const int dots=3*adv(U'.');
                while(!chars.empty() && len+dots>w-4) {len-=adv(chars.back());chars.pop_back();}
                chars+=U"...";len+=dots;
            }
            lines.push_back({std::move(chars),len});
        }
        int lead=px*5/4;
        int base=y+(h-(int(lines.size())-1)*lead)/2+px*36/100;
        for(auto& row:lines) {
            int pos=x+(align==Right?w-row.len:align==Center?(w-row.len)/2:0);
            for(char32_t cp:row.chars) {
                const auto& g=face.get(px,static_cast<int>(cp));
                stamp(pos,base,g,paint);
                pos+=g.advance;
            }
            base+=lead;
        }
    }
    void button(int x,int w,std::string_view key,std::string_view hint,int y=907) {
        int bw=key.size()==1?42:key.size()<=4?85:115;
        box(x,y,bw,42,0x3b3325);
        box(x,y+40,bw,2,line);
        label(x,y,bw,42,key,gold,22,Bold,Center);
        label(x+bw+12,y,w-bw-12,42,hint,bright,23);
    }
};
} // namespace crui
