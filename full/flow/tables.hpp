#pragma once
// Translate TwilitRealm 1.0.6 message and graph definitions to Courage Reborn's
// host-endian BMG representation. All buffers are process-local copies. The
// archive, disc image, and save files are never modified here.
#include <array>
#include <cstring>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace crflow {
using Bytes = std::vector<std::uint8_t>;
using Names = std::unordered_map<std::string,std::uint16_t>;
using Context = RandomizerContext;
constexpr unsigned groups = 9;
constexpr unsigned customMessage = 0x7000;
constexpr unsigned customFlow = 0x6000;

inline void check(bool condition, const char* what) {
    if (!condition) throw std::runtime_error(what);
}

template<typename T>
T load(const std::uint8_t* data) {
    T n;
    std::memcpy(&n, data, sizeof n);
    return n;
}
inline unsigned read16(const Bytes& b, std::size_t at) {
    check(at+2<=b.size(),"Short BMG field");
    return load<std::uint16_t>(b.data()+at);
}
inline void set16(Bytes& b, std::size_t at, unsigned v) {
    check(v<=65535 && at+2<=b.size(),"Invalid BMG u16 field");
    std::uint16_t x=static_cast<std::uint16_t>(v);
    std::memcpy(b.data()+at,&x,2);
}
inline void set32(Bytes& b, std::size_t at, std::uint32_t v) {
    check(at+4<=b.size(),"Invalid BMG u32 field");
    std::memcpy(b.data()+at,&v,4);
}
inline bool sameTag(const std::uint8_t* ptr, const char* tag) {
    return !std::memcmp(ptr,tag,4) ||
        (ptr[0]==tag[3] && ptr[1]==tag[2] && ptr[2]==tag[1] && ptr[3]==tag[0]);
}

struct Plan {
    Names labels;
    void prepare(const Context& context, unsigned group) {
        labels.clear();
        for (auto& flow:context.mFlowNodes) {
            if (flow.group!=group || flow.patchIndex.has_value()) continue;
            check(labels.size()<256,"Too many actor flows");
            const auto id=customFlow+group*256+labels.size();
            check(labels.emplace(flow.name,static_cast<std::uint16_t>(id)).second,"Duplicate actor flow");
        }
    }
    void bind(Context::ActorData& actor) const {
        if (actor.flow.empty()) return;
        auto id=labels.at(actor.flow);
        // stage_actor_data_class.base.angle.x in the x64 host layout.
        set16(actor.bytes,24,id);
    }
};

inline std::uint16_t operation(const std::string& name, bool event) {
    // Native indices from the 1.0.6 SDK. Extra handlers are dispatched
    // before CR indexes its fixed-size event and query function tables.
    static const Names queries={
        {"select 2",0},{"event flag",1},{"rupees",6},{"save switch",12},
        {"item owned",21},{"empty bottles",24},{"select 2 cancel",35},{"select 3 cancel",36},
        {"randomizer event flag",53},{"randomizer change time",54},{"randomizer return to spawn",55}};
    static const Names events={
        {"set event flag",0},{"remove rupees",3},{"start event",8},{"select vertical",13},
        {"set switch",14},{"shop sold out",24},{"add donation",41},{"no-op",42},
        {"randomizer change time",43},{"randomizer return to spawn",44},{"randomizer remove trade item",45}};
    return (event?events:queries).at(name);
}

struct Resource {
    Bytes contents;
    struct Counter { unsigned id; std::size_t offset; std::string pattern; };
    std::vector<Counter> counters;
    unsigned messageCount=0;
    void format(unsigned id, unsigned amount) {
        for (const auto& entry:counters) {
            if (entry.id!=id) continue;
            auto text=entry.pattern;
            auto split=text.find("{}");
            if (split==std::string::npos) return;
            text.replace(split,2,std::to_string(amount));
            if (text.size()+1>entry.pattern.size()+8 || entry.offset+text.size()+1>contents.size()) return;
            std::memcpy(contents.data()+entry.offset,text.c_str(),text.size()+1);
        }
    }

    void build(const std::uint8_t* original, const Context& ctx, const Plan& plan, unsigned group, int language) {
        check(original && sameTag(original,"MESG") && sameTag(original+4,"bmg1"),"Unknown BMG signature");
        std::size_t size=load<std::uint32_t>(original+8);
        const auto count=load<std::uint32_t>(original+12);
        check(size>=32 && size<=16777216 && count<=32 && group<groups,"Invalid BMG header");
        check(original[16]!=2,"Unsupported BMG encoding");
        std::vector<Bytes> blocks;
        blocks.reserve(count);
        std::size_t off=32;
        for (unsigned i=0;i<count;++i) {
            check(off+8<=size,"BMG section header overrun");
            auto len=load<std::uint32_t>(original+off+4);
            check(len>=8 && len<=size-off,"BMG section overrun");
            blocks.emplace_back(original+off,original+off+len);
            off+=len;
        }
        auto block=[&](const char* name)->Bytes& {
            for (auto& b:blocks) if (sameTag(b.data(),name)) return b;
            throw std::runtime_error("Missing BMG section");
        };
        auto& inf=block("INF1");
        auto& dat=block("DAT1");
        auto& mid=block("MID1");
        check(&inf==&blocks.front() && &dat==&blocks.at(1),"Unexpected BMG order");
        const unsigned originals=read16(inf,8);
        check(read16(inf,10)==20 && 16+20*originals<=inf.size(),"Unexpected message table");
        check(read16(mid,8)==originals && 16+4*originals<=mid.size() && mid[11]<=2,"Incompatible message ID table");
        Names messages;
        auto textMap=ctx.mTextOverrides.find(language);
        if (textMap==ctx.mTextOverrides.end()) textMap=ctx.mTextOverrides.find(0);
        // Append to DAT1 instead of replacing variable-length strings in situ.
        auto text=[&](std::size_t entry,unsigned id,const std::string& str) {
            check(dat.size()<16777216 && str.size()<=65535,"Message too long");
            set32(inf,entry,static_cast<unsigned>(dat.size()-8));
            const bool counter=(group==0 && (id==325 || id==335));
            if (counter) counters.push_back({id,dat.size(),str});
            dat.insert(dat.end(),str.begin(),str.end());
            dat.resize(dat.size()+(counter?8:1),0);
        };
        for (unsigned i=0;i<originals;++i) {
            const auto entry=16+20*i;
            const unsigned id=read16(inf,entry+4);
            check(id<customMessage || id>=customMessage+groups*256,"Message ID conflict");
            if (textMap!=ctx.mTextOverrides.end()) {
                auto found=textMap->second.find((group<<16)|id);
                if (found!=textMap->second.end() && !found->second.empty()) text(entry,id,found->second);
            }
        }
        for (auto& m:ctx.mCustomMessages) {
            if (m.group!=group) continue;
            auto value=m.text.find(language);
            if (value==m.text.end() || value->second.empty()) value=m.text.find(0);
            check(value!=m.text.end() && messages.size()<256,"Invalid custom message");
            unsigned index=originals+static_cast<unsigned>(messages.size());
            const unsigned id=customMessage+group*256+static_cast<unsigned>(messages.size());
            check(index<=0xfeff && messages.emplace(m.name,static_cast<std::uint16_t>(index)).second,
                  "Duplicate custom message");
            const auto entry=16+index*20;
            inf.resize(entry+20);
            mid.resize(16+4*(index+1));
            set16(inf,entry+4,id);
            const auto& s=m.style;
            set16(inf,entry+6,s.eventLabelId);
            inf[entry+8]=s.speaker;
            inf[entry+9]=s.boxKind;
            inf[entry+10]=s.drawType;
            inf[entry+11]=s.boxPosition;
            inf[entry+12]=0xff;
            inf[entry+13]=s.lineAlignment;
            inf[entry+14]=s.speakerMood;
            inf[entry+15]=s.cameraAttr;
            inf[entry+16]=s.talkAnim;
            inf[entry+17]=s.faceAnim;
            set16(inf,entry+18,s.trailingData);
            text(entry,id,value->second);
            set32(mid,16+index*4,id<<(mid[11]*8));
            mid[10]&=0x0f; // Appended IDs may not preserve the original sort order.
        }
        messageCount=static_cast<unsigned>(messages.size());
        set16(inf,8,originals+messageCount);
        set16(mid,8,originals+messageCount);

        bool needsFlow=false;
        for (auto& f:ctx.mFlowNodes) if (f.group==group) needsFlow=true;
        if (needsFlow) {
            auto& flw=block("FLW1");
            auto& fli=block("FLI1");
            auto num=read16(flw,8), edgeCount=read16(flw,10), labels=read16(fli,8);
            check(16+num*8+edgeCount*2<=flw.size() && 16+labels*8<=fli.size(),"Invalid flow graph");
            Bytes edges(flw.begin()+16+num*8,flw.begin()+16+num*8+edgeCount*2);
            // Preserve optional parallel bookkeeping bytes used by some builds.
            Bytes suffix(flw.begin()+16+num*8+edgeCount*2,flw.end());
            const auto end=num+static_cast<unsigned>(plan.labels.size());
            check(end<=0xffff,"Too many flow nodes");
            flw.resize(16+end*8);
            fli.resize(16+labels*8);
            Names nodes;
            for (auto& [name,label]:plan.labels) {
                auto node=num+(label&255);
                nodes.emplace(name,static_cast<std::uint16_t>(node));
                const auto at=fli.size();
                fli.resize(at+8);
                set32(fli,at,static_cast<unsigned>(label)<<16);
                set16(fli,at+4,node);
                ++labels;
            }
            auto destination=[&](const Context::FlowReference& ref)->unsigned {
                if (!ref.nativeId) return nodes.at(ref.name);
                check(*ref.nativeId==65535 || *ref.nativeId<num,"Unknown native flow node");
                return *ref.nativeId;
            };
            auto link=[&](const Context::FlowReference& ref) {
                const auto at=edges.size();
                edges.resize(at+2);
                set16(edges,at,destination(ref));
                ++edgeCount;
            };
            for (auto& f:ctx.mFlowNodes) {
                if (f.group!=group) continue;
                unsigned idx=f.patchIndex ? *f.patchIndex : nodes.at(f.name);
                check(idx<(f.patchIndex?num:end),"Patch outside native flow table");
                auto at=16+idx*8;
                if (f.type==Context::FlowNodeType::MESSAGE) {
                    unsigned i=f.message.nativeId ? *f.message.nativeId : messages.at(f.message.name);
                    check(i<originals+messageCount,"Unknown native message index");
                    flw[at]=1; flw[at+1]=0;
                    set16(flw,at+2,i);
                    set16(flw,at+4,destination(f.next));
                    set16(flw,at+6,0);
                } else if (f.type==Context::FlowNodeType::BRANCH) {
                    check(!f.results.empty() && f.results.size()<=255,"Invalid flow branch");
                    flw[at]=2; flw[at+1]=static_cast<std::uint8_t>(f.results.size());
                    set16(flw,at+2,operation(f.operation,false));
                    set16(flw,at+4,f.parameters); set16(flw,at+6,edgeCount);
                    for (auto& ref:f.results) link(ref);
                } else {
                    auto op=operation(f.operation,true);
                    flw[at]=3; flw[at+1]=static_cast<std::uint8_t>(op);
                    set16(flw,at+2,edgeCount);
                    // getParam(u16*,u16*) expects the first half-word first.
                    if (op==0 || op==8 || op==14) {
                        set16(flw,at+4,f.parameters>>16);
                        set16(flw,at+6,f.parameters&65535);
                    } else set32(flw,at+4,f.parameters);
                    link(f.next);
                }
            }
            set16(fli,8,labels); set16(flw,8,end); set16(flw,10,edgeCount);
            flw.insert(flw.end(),edges.begin(),edges.end());
            flw.insert(flw.end(),suffix.begin(),suffix.end());
        }
        contents.assign(original,original+32);
        for (auto& b:blocks) {
            if (&b==&dat) for (auto& c:counters) c.offset+=contents.size();
            b.resize((b.size()+31)&~std::size_t(31),0);
            set32(b,4,static_cast<unsigned>(b.size()));
            contents.insert(contents.end(),b.begin(),b.end());
        }
        set32(contents,8,static_cast<unsigned>(contents.size()));
    }
};
} // namespace crflow
