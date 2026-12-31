#ifndef NOMINMAX
#define NOMINMAX
#endif
#include "settings.hpp"
#include "canvas.hpp"
#include "menu.hpp"

namespace {
using namespace crui;
using namespace courage::setup;
using PanelPtr=std::shared_ptr<const Panel>;
using Clock=std::chrono::steady_clock;

void header(Canvas& c, const string& title, const string& subtitle) {
    c.background();
    c.label(94,50,1120,40,"COURAGE REBORN    /    FILE SELECT",gold,22,Bold);
    c.label(91,86,1230,62,title,bright,title.size()<=24?42:32,Display);
    c.label(940,54,758,74,subtitle,pale,24,Regular,Right,2);
}
void selection(Canvas& c,int x,int y,int w,int h) {
    c.box(x,y,w,h,selected);
    c.box(x,y,5,h,gold);
    c.diamond(x+22,y+h/2,6,ink);
}
void confirmation(Canvas& c, const string& title, const string& description,
                  const string& action, const string& cancel) {
    c.box(260,307,1272,394,0x0e0d0a);
    c.box(265,312,1262,384,card);
    c.lineAt(266,312,1260);
    c.lineAt(266,696,1260);
    c.label(328,347,1136,74,title,gold,40,Bold);
    c.label(328,426,1136,146,description,bright,28,Regular,Left,4);
    c.button(328,520,"A",action,605);
    c.button(920,545,"B",cancel,605);
}
PanelPtr keyboard(const Menu& m) {
    auto p=std::make_shared<Panel>();
    Canvas c(*p);
    header(c,"Edit seed name",to_string(m.editing.size())+" / 120 bytes");
    c.box(128,186,1536,105,card);
    c.label(152,191,1488,95,m.editing+"_",mint,27,Regular,Left,2);
    for(int i=0;i<70;++i) {
        int x=128+154*(i%10), y=320+71*(i/10);
        bool on=m.letter==i;
        c.box(x,y,146,63,on?selected:card);
        char ch=Menu::keys[i];
        c.label(x,y,146,63,ch==' '?"Space":string(1,ch),on?ink:bright,29,Bold,Center);
    }
    c.label(128,818,1536,52,m.note,gold,26);
    c.button(94,276,"D-pad","Move");
    c.button(370,206,"A","Type");
    c.button(576,228,"X","Erase");
    c.button(804,221,"Y","Clear");
    c.button(1025,437,"Menu","Save name");
    c.button(1462,237,"B","Cancel");
    return p;
}
PanelPtr settingsPanel(Menu& m) {
    if(m.isTyping)return keyboard(m);
    auto p=std::make_shared<Panel>();
    Canvas c(*p);
    header(c,"Randomizer","Seed   "+m.p.cfg.GetSeed());
    c.box(94,183,361,661,card);
    for(int i=0;i<numberTabs;++i) {
        int y=191+i*43;
        if(i==m.tab) {
            c.box(94,y,361,43,0x493c26);
            c.box(94,y,5,43,gold);
        }
        c.label(121,y,322,43,labels[i],i==m.tab?gold:pale,24,i==m.tab?Bold:Regular);
    }
    c.label(494,175,937,57,m.title(),bright,34,Bold);
    c.label(1440,176,258,57,to_string(m.cursor()+1)+" / "+to_string(m.count()),pale,24,Bold,Right);
    int first=m.start();
    for(int i=first;i<std::min(first+visibleRows,m.count());++i) {
        auto row=m.row(i);
        int y=242+(i-first)*48;
        bool on=i==m.cursor();
        if(on)selection(c,487,y,1211,47);
        else if((i-first)%2==0)c.box(487,y,1211,47,card);
        if(!on && row.changed)c.diamond(508,y+23,5,gold);
        bool isHash=m.place()==Tab::Start && i==0 && !m.expected.empty();
        c.label(527,y,row.value.empty()?1144:isHash?580:760,47,row.label,on?ink:bright,24,on?Bold:Regular);
        c.label(isHash?1110:1292,y,isHash?559:377,47,row.value,
                on?ink:row.changed?gold:pale,24,on?Bold:Regular,Right);
    }
    c.label(501,735,1171,121,m.note.empty()?m.row(m.cursor()).help:m.note,
            m.note.empty()?pale:gold,24,Regular,Left,4);
    c.button(94,250,"LB/RB","Section");
    c.button(344,201,"LT/RT","Page");
    c.button(545,293,"D-pad","Move / edit");
    c.button(838,174,"A","Choose");
    c.button(1012,178,"X","Default");
    c.button(1190,138,"Y","Roll");
    c.button(1328,227,"Menu","Play");
    c.button(1555,146,"B","Back");
    if(m.resetPrompt)confirmation(c,"Restore defaults?",
        "This resets the current rules and starting inventory. Your seed name and saved files stay the same.",
        "Restore defaults","Cancel");
    if(m.savePrompt)confirmation(c,"Save preset "+to_string(m.slot)+"?",
        "This replaces the settings in this preset slot. Saved games are kept separately.","Save preset","Cancel");
    return p;
}

PanelPtr waitingPanel(const string& name,int seconds) {
    auto p=std::make_shared<Panel>();
    Canvas c(*p);
    header(c,"Randomizer","Preparing seed");
    c.label(270,281,1252,93,"Generating world",bright,46,Bold,Center);
    c.label(270,386,1252,98,name,gold,30,Regular,Center,2);
    for(int i=0;i<5;++i)c.diamond(width/2-92+i*46,539,i==seconds%5?11:6,i==seconds%5?mint:line);
    c.label(270,603,1252,60,"Checking item placements, routes and hints",pale,27,Regular,Center);
    c.label(270,671,1252,57,to_string(seconds)+" s",pale,24,Bold,Center);
    c.button(94,640,"B","Return to file selection");
    return p;
}

struct Session {
    fs::path base;
    std::unique_ptr<Menu> menu;
    string resume;
    string error;
    string name;
    PanelPtr picture;
    bool history=false, queued=false;
    Clock::time_point start;
    int seconds=0;
    std::unique_ptr<Engine> ready;
    void fail(const string& message) {
        std::fprintf(stderr,"Randomizer settings: %s\n",message.c_str());
        error=message.empty()?"Unable to prepare this seed.":message;
        auto frame=std::make_shared<Panel>();
        Canvas c(*frame);
        header(c,"Randomizer",resume);
        confirmation(c,"Could not open this world",error,"Try again",menu?"Edit settings":"File selection");
        picture=std::move(frame);
    }
};

std::unique_ptr<Session> current;
// One generator at a time. A canceled worker owns only its own input snapshot
// and generated engine. It can finish without touching the game or save card.
// Keep its future alive so canceling never joins the worker on the game thread.
std::future<std::unique_ptr<Engine>> pending;
bool working() {
    return pending.valid() && pending.wait_for(std::chrono::seconds(0))!=std::future_status::ready;
}
void generate(Session& s) {
    const bool direct=!s.resume.empty();
    auto hash=direct?s.resume:s.menu->expected;
    s.name=direct?hash:s.menu->p.cfg.GetSeed();
    auto snapshot=direct?nullptr:std::make_unique<Profile>(s.menu->p);
    s.seconds=0;
    s.picture=waitingPanel(s.name,0);
    s.start=Clock::now();
    pending=std::async(std::launch::async,[base=s.base,hash,profile=std::move(snapshot)]() mutable {
        if(!profile) {
            check(safeHash(hash),"Invalid saved seed name.");
            auto dir=base/"seeds"/hash;
            check(fs::is_directory(fs::symlink_status(dir)),"Saved seed folder is missing.");
            profile=std::make_unique<Profile>(Profile::load(dir/"courage-profile.yaml"));
        }
        auto instance=std::make_unique<Engine>(base);
        profile->generate(base,*instance,hash);
        return instance;
    });
}
void initialize(Session& s) {
    // A rapid reopen waits for the previous generator to drain. Ignore
    // its world and then load only the newly selected file's settings.
    if(working()) {
        s.queued=true;
        s.picture=cr_gate_picture("Randomizer","Finishing the previous generation.",
            {{"Return to file selection","Your selected file will open automatically when ready."}},0,"");
        return;
    }
    pending={};
    s.queued=false;
    if(!s.resume.empty())generate(s);
    else {
        s.menu=std::make_unique<Menu>(s.base);
        if(s.history)s.menu->jump(Tab::History);
        s.picture=settingsPanel(*s.menu);
    }
}
} // namespace

std::shared_ptr<const crtracker::Panel> cr_gate_picture(
    const std::string& title, const std::string& subtitle,
    const std::vector<std::pair<std::string, std::string>>& rows,
    int cursor, const std::string& note) {
    auto p=std::make_shared<Panel>();
    Canvas c(*p);
    c.background();
    c.label(94,50,1000,40,"COURAGE REBORN    /    FILE SELECT",gold,22,Bold);
    c.label(91,86,1474,62,title,bright,title.size()<=38?42:32,Display);
    int count=static_cast<int>(rows.size());
    auto index=std::clamp(cursor,0,std::max(0,count-1));
    if(count>5)c.label(1550,82,148,66,std::to_string(index+1)+" / "+std::to_string(count),pale,23,Bold,Right);
    c.label(101,168,1590,78,subtitle,pale,27,Regular,Left,2);
    int first=std::clamp(index-2,0,std::max(0,count-5));
    int top=261+std::max(0,5-count)*50;
    for(int i=first;i<std::min(first+5,count);++i) {
        auto& [name,detail]=rows.at(i);
        bool on=i==index;
        int y=top+(i-first)*103;
        if(on)selection(c,97,y,1598,94);
        else c.box(97,y,1598,94,card);
        c.label(149,y+(detail.empty()?0:4),1492,detail.empty()?94:46,name,on?ink:bright,
                name.size()>68?25:30,Bold);
        c.label(149,y+47,1492,41,detail,on?0x483922:pale,23);
    }
    c.label(103,779,1586,85,note,gold,25,Regular,Left,2);
    c.button(94,288,"D-pad","Move");
    c.button(382,208,"A","Choose");
    c.button(590,215,"B","Back");
    return p;
}

bool cr_settings_open(const std::filesystem::path& base,const std::string& hash,bool history) {
    if(current)return false;
    auto session=std::make_unique<Session>();
    session->base=base;
    session->resume=hash;
    session->history=history;
    try {
        initialize(*session);
        current=std::move(session);
        return true;
    } catch(const std::exception& e) {
        std::fprintf(stderr,"Randomizer setup unavailable: %s\n",e.what());
        return false;
    }
}
SetupState cr_settings_step(SetupInput input) {
    if(!current)return SetupState::Leave;
    auto& s=*current;
    if(s.ready)return SetupState::Ready;
    try {
        if(s.queued) {
            if(input==SetupInput::B || input==SetupInput::A)return SetupState::Leave;
            if(!working())initialize(s);
        } else if(!s.error.empty()) {
            if(input==SetupInput::B) {
                if(!s.menu)return SetupState::Leave;
                s.error.clear();
                s.picture=settingsPanel(*s.menu);
            } else if(input==SetupInput::A) {
                s.error.clear();
                if(s.menu)generate(s);
                else initialize(s);
            }
        } else if(pending.valid()) {
            if(input==SetupInput::B)return SetupState::Leave;
            if(!working()) {
                s.ready=pending.get();
                return SetupState::Ready;
            }
            auto seconds=static_cast<int>(std::chrono::duration_cast<std::chrono::seconds>(Clock::now()-s.start).count());
            if(seconds!=s.seconds)s.picture=waitingPanel(s.name,s.seconds=seconds);
        } else if(input!=SetupInput::None && s.menu) {
            auto& menu=*s.menu;
            if(s.history && menu.place()==Tab::History && input==SetupInput::B)return SetupState::Leave;
            Choice action;
            try {
                action=menu.input(input);
            } catch(const std::exception& e) {
                menu.note=e.what();
                action=Choice::Open;
            }
            if(action==Choice::Leave)return SetupState::Leave;
            if(action==Choice::Begin)generate(s);
            else s.picture=settingsPanel(menu);
        }
    } catch(const std::exception& e) {s.fail(e.what());}
    catch(...) {s.fail("Unexpected generation error. Try another seed.");}
    return SetupState::Open;
}
std::shared_ptr<const crtracker::Panel> cr_settings_picture() {
    return current?current->picture:nullptr;
}
std::unique_ptr<randomizer::Randomizer> cr_settings_take() {
    if(!current)return {};
    return std::move(current->ready);
}
void cr_settings_close() { current.reset(); }

void cr_settings_shutdown() {
    cr_settings_close();
    if(pending.valid())pending.wait();
    pending={};
}
