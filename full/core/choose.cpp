// File selection is the only owner of world changes. No new game process,
// startup picker, or change to the user's configured save path is needed.
#include "slot.hpp"
#include "../settings/settings.hpp"
#include "../tracker/catalog.hpp"
#include "generator/randomizer.hpp"
#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <utility>
#include <vector>

namespace cr::uwp { const std::filesystem::path& localFolder(); }
extern void cr_prepare(randomizer::Randomizer&);
extern void cr_release_seed();
extern const char* cr_card_hash();
extern const char* cr_card_file();
extern const char* cr_default_card();
extern bool cr_switch_card(const char*);

namespace fs = std::filesystem;
fs::path cr_data() {return cr::uwp::localFolder()/"DusklightCR"/"1.0.6";}
fs::path cr_profile_path() {
    auto root=cr::uwp::localFolder()/"saves"/"dusklight-progress";
    if(const char* h=cr_card_hash())return root/h;
    return root;
}
namespace {
using std::string;
using std::vector;
using Frame=std::shared_ptr<const crtracker::Panel>;
std::unique_ptr<randomizer::Randomizer> engine;
string prepared;
void releaseWorld(){
    if(engine)cr_release_seed();
    engine.reset();
    prepared.clear();
}

enum class Page {Closed, New, Cards, Setup, Error, Release};
enum class Command {Normal, Random, Saved, Browse, Card, Back};
struct Entry {Command cmd; string title, detail, path;};
struct Selector {
    Page page=Page::Closed;
    int slot=-1,cursor=0,result=0;
    bool loading=false,fromNew=false;
    string expected,note,change;
    vector<Entry> entries;
    Frame panel;

    void finish(int value){
        page=Page::Release;
        result=value;
    }
    void paint(){
        vector<std::pair<string,string>> rows;
        for(auto& e:entries)rows.emplace_back(e.title,e.detail);
        string title,sub;
        if(page==Page::New){
            title="New quest log";
            sub="File "+std::to_string(slot+1)+"   /   Choose how to play";
        }else if(page==Page::Cards){
            title="More saves";
            sub="Choose a group of quest logs to display in file selection.";
        }else{
            title="Unable to open file";
            sub="No save data was changed.";
        }
        panel=cr_gate_picture(title,sub,rows,cursor,note);
    }
    void error(const string& why){
        std::fprintf(stderr,"Quest log selection: %s\n",why.c_str());
        cr_settings_close();
        cursor=0;page=Page::Error;
        entries={{Command::Back,"Return to file selection","Check the seed profile and try again.",{}}};
        note=why;paint();
    }
    void newFile(){
        page=Page::New;cursor=0;fromNew=true;expected.clear();
        entries={{Command::Normal,"Ordinary game","Start a regular adventure in this slot.",{}},
                 {Command::Random,"Randomizer","Choose settings and generate a new world.",{}},
                 {Command::Saved,"Use a saved seed","Start a new file with an existing set of rules.",{}},
                 {Command::Browse,"More saves","Continue an older randomized file or switch save cards.",{}}};
        note="Your other quest logs stay in place.";
        paint();
    }
    void cards(){
        page=Page::Cards;cursor=0;entries.clear();
        auto active=cr_card_file();
        auto seed=cr_card_hash();
        entries.push_back({Command::Card,"Main quest logs","Regular and randomized files on your default save card.",{}});
        auto base=cr::uwp::localFolder()/"saves";
        std::error_code ec;
        for(const auto& d:fs::directory_iterator(base/"dusklight-progress",ec)){
            const auto name=d.path().filename().string();
            if(!crslot::valid(name) || !fs::is_directory(d.symlink_status(ec)) ||
               !fs::is_regular_file(fs::symlink_status(d.path()/"gczelda2.gci",ec)))continue;
            string detail=seed && name==seed?"Current randomized save":"Earlier randomized save";
            if(!fs::is_regular_file(cr_data()/"seeds"/name/"courage-profile.yaml",ec))
                detail="Missing seed profile. Restore it before playing.";
            entries.push_back({Command::Card,name,detail,"saves/dusklight-progress/"+name});
        }
        std::sort(entries.begin()+1,entries.end(),[](const Entry& a,const Entry& b){return a.title<b.title;});
        for(const auto& d:fs::directory_iterator(base,ec)){
            if(!fs::is_regular_file(d.symlink_status(ec)))continue;
            const auto name=d.path().filename().string();
            auto ext=d.path().extension().string();
            if(ext!=".gci" && ext!=".GCI")continue;
            if(name==cr_default_card())continue;
            entries.push_back({Command::Card,name,active && name==active?"Current save card":"Additional save card","saves/"+name});
        }
        note=entries.size()==1?"No other saves found. Select an empty quest log to create a randomized file.":
             "Files open in their original folders. Press Y in file selection to switch back.";
        entries.push_back({Command::Card,"New save card","Add three empty slots without replacing a quest log.",":new:"});
        paint();
    }
    void settings(const string& hash,bool saved){
        expected=hash;
        if(!expected.empty() && (!crslot::valid(expected) ||
           !fs::is_regular_file(cr_data()/"seeds"/expected/"courage-profile.yaml"))){
            error("Missing seed profile for "+expected+". Restore its folder in DusklightCR/1.0.6/seeds.");
            return;
        }
        if(!cr_settings_open(cr_data(),expected,saved)){
            error("The seed settings could not be opened.");return;
        }
        page=Page::Setup;
        panel=cr_settings_picture();
    }
    void ready(){
        auto next=cr_settings_take();
        cr_settings_close();
        if(!next || !next->GetWorld())throw std::runtime_error("No generated world was returned.");
        string hash=next->GetConfig().GetHash();
        if(!crslot::valid(hash)||(!expected.empty() && expected!=hash)||
           !fs::is_regular_file(cr_data()/"seeds"/hash/"courage-profile.yaml"))
            throw std::runtime_error("The selected profile does not match this quest log.");
        try{
            cr_prepare(*next);
            cr_tracker_init(*next);
            prepared=hash;
            engine=std::move(next);
        }catch(...){
            cr_release_seed();prepared.clear();throw;
        }
        std::fprintf(stderr,"Quest log %d prepared seed %s\n",slot+1,prepared.c_str());
        finish(1);
    }
    void step(SetupInput key){
        if(page==Page::Setup){
            auto state=cr_settings_step(key);
            if(state==SetupState::Ready){ready();return;}
            if(state==SetupState::Leave){
                cr_settings_close();
                if(fromNew)newFile();else finish(0);
                return;
            }
            panel=cr_settings_picture();
            return;
        }
        if(key==SetupInput::None)return;
        if(key==SetupInput::B){
            if(page==Page::Cards && fromNew)newFile();
            else finish(0);
            return;
        }
        if(entries.empty())return;
        if(key==SetupInput::A || key==SetupInput::Play){
            auto entry=entries.at(cursor);
            switch(entry.cmd){
            case Command::Normal:finish(1);break;
            case Command::Random:settings(expected,false);break;
            case Command::Saved:settings({},true);break;
            case Command::Browse:cards();break;
            case Command::Back:finish(0);break;
            case Command::Card:change=entry.path;finish(2);break;
            }
            return;
        }
        int n=int(entries.size());
        int delta=key==SetupInput::Up?-1:key==SetupInput::Down?1:
            key==SetupInput::PageUp?-5:key==SetupInput::PageDown?5:0;
        if(delta){
            cursor=std::abs(delta)==1?(cursor+n+delta)%n:std::clamp(cursor+delta,0,n-1);
            paint();
        }
    }
} gate;
}

const char* cr_seed_hash(){return engine?prepared.c_str():nullptr;}
bool cr_gate_busy(){return gate.page!=Page::Closed;}
void cr_gate_reset(){
    if(gate.page==Page::Setup)cr_settings_close();
    gate={};
    releaseWorld();
}
void cr_gate_abort(){
    cr_settings_close();gate={};releaseWorld();
}
bool cr_gate_begin(int slot,bool existing,const unsigned char* data,bool browse){
    if(cr_gate_busy())return true;
    try{
        cr_gate_reset();
        gate.slot=slot;gate.loading=existing;
        if(browse){gate.cards();return true;}
        string hash;
        if(const char* legacy=cr_card_hash())hash=legacy;
        if(existing && crslot::tagged(data)){
            auto tag=crslot::read(data);
            if(tag.empty()||(!hash.empty() && tag!=hash)){
                gate.error("The seed information for this quest log is invalid.");return true;
            }
            hash=tag;
        }
        if(!hash.empty()){
            if(existing)gate.settings(hash,false);
            else{
                gate.page=Page::New;
                gate.expected=hash;
                gate.entries={{Command::Random,"Another file on this seed",hash,{}},
                              {Command::Card,"Main quest logs","Choose an ordinary game or a different seed.",{}},
                              {Command::Browse,"More saves","Choose another set of quest logs.",{}}};
                gate.note="This older save card belongs to one seed.";
                gate.paint();
            }
            return true;
        }
        if(existing){
            if(data && !std::memcmp(data,"CRSKY\1",6) && (data[6]^data[7])==255){
                gate.error("Open this earlier file from its original seed folder with Y.");return true;
            }
            return false;
        }
        gate.newFile();
    }catch(const std::exception& e){gate.error(e.what());}
    return true;
}
Frame cr_gate_step(SetupInput key,bool released){
    try{
        if(gate.page==Page::Release){
            if(released){gate.page=Page::Closed;gate.panel.reset();}
        }else if(cr_gate_busy())gate.step(key);
    }catch(const std::exception& e){gate.error(e.what());}
    return gate.panel;
}
// Consume on the native selector's next simulation tick, after pad release.
// Never remount from a render callback or while copying or writing a save.
int cr_gate_consume(int slot,bool existing){
    if(cr_gate_busy())return -1;
    if(!gate.result)return 0;
    const int result=std::exchange(gate.result,0);
    if(gate.slot!=slot || gate.loading!=existing){
        cr_gate_reset();return -1;
    }
    if(result==2 && !cr_switch_card(gate.change.empty()?nullptr:gate.change.c_str())){
        gate.error("The save card could not be opened. The previous selection is still active.");return -1;
    }
    gate={};
    return result;
}

// Native file-info fields have 64-byte buffers. Keep the play-time field.
bool cr_quest_label(const unsigned char* record,char* date){
    if(!record || !date)return false;
    try{
        const auto hash=crslot::read(record);
        const char* seed=crslot::tagged(record)?(hash.empty()?"Check profile":hash.c_str()):cr_card_hash();
        if(!seed)return false;
        std::snprintf(date,64,std::strlen(seed)>18?"%.15s...":"%s",seed);
        return true;
    }catch(...){return false;}
}
