#pragma once
#include "model.hpp"
#include "settings.hpp"
#include <chrono>
#include <functional>

namespace courage::setup {
enum class Tab { Start, Logic, Pool, Keys, Timesavers, More, Gates, Hints, Entrances,
                 Tricks, Mix, Inventory, Exclusions, History, Files, Count };
using Input=SetupInput;
enum class Choice { Open, Begin, Leave };
inline constexpr int numberTabs=static_cast<int>(Tab::Count);
inline constexpr int visibleRows=10;
inline constexpr std::array<const char*,numberTabs> labels={
    "Seed", "Logic & access", "Item pool", "Dungeon keys", "Time savers", "Game rules",
    "Dungeon access", "Hints", "Entrances", "Logic tricks", "Mixed pools",
    "Starting inventory", "Excluded locations", "Saved seeds", "Files & presets"
};
inline constexpr std::array<const char*,numberTabs> firstNames={
    "", "Logic Rules", "Golden Bugs", "Small Keys", "Skip Prologue", "Starting Form",
    "Lakebed Does Not Require Water Bombs", "Number of Path Hints", "Randomize Starting Spawn",
    "Back Slice as Sword", "", "", "", "", ""
};
struct Row {
    string label, value, help;
    bool changed=false;
};
struct Menu {
    fs::path base;
    Profile p;
    string expected;
    std::array<vector<string>,numberTabs> rows;
    std::array<int,numberTabs> cursors{};
    int tab=0, slot=1;
    string note, editing;
    bool isTyping=false, resetPrompt=false, savePrompt=false;
    int letter=0;
    static constexpr std::string_view keys="ABCDEFGHIJ"
                                            "KLMNOPQRST"
                                            "UVWXYZabcd"
                                            "efghijklmn"
                                            "opqrstuvwx"
                                            "yz01234567"
                                            "89-_.!+@# ";
    static int id(Tab t) { return static_cast<int>(t); }
    Tab place() const { return static_cast<Tab>(tab); }
    int count() const { return static_cast<int>(rows[tab].size()); }
    int cursor() const { return cursors[tab]; }
    int start() const {
        return std::clamp(cursor()-visibleRows/2,0,std::max(0,count()-visibleRows));
    }
    string title() const { return labels[tab]; }
    void jump(Tab t){ tab=id(t); }
    void dirty() { expected.clear(); }
    void checkForced() {
        const string keysChanged=p.force();
        if(!keysChanged.empty()) note="Linked settings enabled: "+keysChanged;
    }
    explicit Menu(const fs::path& path):base(path) {
        fs::create_directories(base/"presets");
        fs::create_directories(base/"seeds");
        p.roll();
        if(fs::exists(base/"latest.yaml")) {
            try {p=Profile::load(base/"latest.yaml");}
            catch(const std::exception& e) {note=string("Could not resume the last profile. ")+e.what();}
        }
        rows[0]={"Generate and play", "Saved seeds", "New random seed", "Edit seed name",
                 "Dungeon keys", "Logic & access", "Starting inventory", "Excluded locations",
                 "Files & presets", "Restore default settings"};
        vector<std::pair<int,string>> ordered;
        for (auto& [name,option]:p.options()) ordered.emplace_back(option.GetInfo()->GetID(),name);
        std::sort(ordered.begin(),ordered.end());
        int target=1;
        for(auto& [index,name]:ordered) {
            for(int i=1;i<=id(Tab::Tricks);++i) if(firstNames[i]==name)target=i;
            rows[target].push_back(name);
        }
        for(auto& key:poolTypes()) rows[id(Tab::Mix)].push_back(key);
        for(auto& [key,maxCount]:limits()) rows[id(Tab::Inventory)].push_back(key);
        for(auto& key:locations()) rows[id(Tab::Exclusions)].push_back(key);
        auto& history=rows[id(Tab::History)];
        vector<std::pair<fs::file_time_type,string>> entries;
        for(auto& dir:fs::directory_iterator(base/"seeds")) {
            try {
                string hash=dir.path().filename().string();
                auto file=dir.path()/"courage-profile.yaml";
                if(safeHash(hash) && fs::is_directory(dir.symlink_status()) && fs::is_regular_file(file))
                    entries.emplace_back(fs::last_write_time(file),hash);
            } catch(const std::exception&) {}
        }
        std::sort(entries.rbegin(),entries.rend());
        for(auto& [when,name]:entries)history.push_back(name);
        if(history.empty())history.push_back("No saved seeds yet");
        rows[id(Tab::Files)]={"Generate spoiler log","Plandomizer","Load plando.yaml",
            "Read SeedName.txt","Import permalink","Export permalink","Preset slot",
            "Save preset","Load preset","Save current setup"};
        checkForced();
    }
    fs::path preset() const { return base/"presets"/("slot-"+to_string(slot)+".yaml"); }
    int group(const string& s) {
        int i=0;
        for(auto& pool:p.pools()) {
            ++i;
            if(std::find(pool.begin(),pool.end(),s)!=pool.end())return i;
        }
        return 0;
    }
    Row row(int i) {
        Row r{rows[tab].at(i),{},{}};
        auto yes=[](bool v){return v?"On":"Off";};
        switch(place()) {
        case Tab::Start:
            switch(i) {
            case 0: r.value=expected.empty()?"Play":expected;
                r.help="Generate this world and return to file selection. Existing saves stay with their original seed."; break;
            case 1: r.help="Reopen an existing seed and use its exact generation settings.";break;
            case 2: r.help="Roll a new seed name and keep your selected rules.";break;
            case 3: r.help="Enter a custom name with your controller. You can also load SeedName.txt from Files & presets."; break;
            case 4: r.value=p.options().at("Small Keys").GetCurrentOption();
                r.help="Choose small keys, big keys, maps and compasses. Set both key types to Anywhere for a world-wide shuffle.";break;
            case 5: r.value=p.options().at("Logic Rules").GetCurrentOption();
                r.help="Review how the official generator checks progression before you start.";break;
            case 6: r.value=to_string(p.inventory().size())+" selected";r.help="Choose which items you start with.";break;
            case 7: r.value=to_string(p.excluded().size())+" excluded";r.help="Keep important rewards away from specific checks.";break;
            case 8: r.help="Choose spoiler output, use plandomizer, import and export permalinks, and save individual presets.";break;
            case 9: r.help="Reset rules, exclusions and inventory, keeping this seed name and all saved seeds.";break;
            }
            break;
        case Tab::Files:
            switch(i) {
            case 0: r.value=yes(p.spoiler);r.help="Changing the spoiler option also changes the official seed hash. Permalinks omit this flag.";break;
            case 1: r.value=yes(p.plando);r.help="Enable explicit item placements from plando.yaml in this randomizer folder. Permalinks omit this file.";break;
            case 2: r.help="Refresh the local plan from plando.yaml and enable it for this run.";break;
            case 3: r.help="Read a custom name from the first line of SeedName.txt.";break;
            case 4: r.help="Read a Dusklight code from Import.txt. Importing restores standard generation. Load any custom plan separately.";break;
            case 5: r.help="Write the current official generator code to permalink.txt. Send custom plans and spoiler flags separately.";break;
            case 6: r.value=to_string(slot)+" / 20";r.help="Choose a local slot for your preferred settings.";break;
            case 7: r.help="Save these options and item lists in slot "+to_string(slot)+".";break;
            case 8: r.help="Load slot "+to_string(slot)+" and keep the current seed name.";break;
            case 9: r.help="Use these exact settings next time, even without generating a world now.";break;
            }
            break;
        case Tab::History:
            r.help=r.label=="No saved seeds yet"?"Generate your first seed to add it here.":
                   "A reviews the rules. Menu opens the highlighted seed directly. Each seed has its own save files.";
            break;
        case Tab::Inventory: {
            int current=p.inventory().contains(r.label)?p.inventory().at(r.label):0;
            r.value=to_string(current)+" / "+to_string(limits().at(r.label)); r.changed=current>0;
            r.help="Start with this many copies. Totals come from the official item pool. Use X to remove this item.";
            break;
        }
        case Tab::Exclusions:
            r.changed=p.excluded().contains(r.label); r.value=r.changed?"Excluded":"Included";
            r.help="An excluded location cannot receive a progression item. Use the triggers to move ten rows at a time.";
            break;
        case Tab::Mix: {
            int index=group(r.label);
            r.value=index?"Pool "+to_string(index):"Separate";r.changed=index!=0;
            r.help="Enable shuffling on the Entrances tab first. Assign types to the same pool to shuffle them together.";
            break;
        }
        default: {
            auto& opt=p.options().at(r.label);
            auto info=opt.GetInfo();
            int n=opt.GetCurrentOptionIndex();
            r.changed=n!=info->GetDefaultOptionIndex();
            r.value=opt.GetCurrentOption();
            r.help=info->GetDescriptions().at(n);
            if(r.help=="No description available.")r.help="Choose the required total for this goal.";
            if(r.changed)r.help+="  Default: "+info->GetDefaultOption()+".";
            break;
        }
        }
        return r;
    }
    Choice input(Input k) {
        if(k==Input::None)return Choice::Open;
        note.clear();
        if(savePrompt||resetPrompt) {
            if(k!=Input::A && k!=Input::B)return Choice::Open;
            bool reset=resetPrompt;
            savePrompt=resetPrompt=false;
            if(k==Input::B)return Choice::Open;
            if(reset) {
                string s=p.cfg.GetSeed();p=Profile();p.cfg.SetSeed(s);dirty();
                note="Default settings restored.";
            } else {
                p.validate();write(preset(),p.snapshot()); note="Saved preset "+to_string(slot)+".";
            }
            return Choice::Open;
        }
        if(isTyping) {
            switch(k) {
            case Input::Up:letter=step(letter,-10,70);break;
            case Input::Down:letter=step(letter,10,70);break;
            case Input::Left:letter=step(letter,-1,70);break;
            case Input::Right:letter=step(letter,1,70);break;
            case Input::A:if(editing.size()<120)editing+=keys[letter];break;
            case Input::B:isTyping=false;break;
            case Input::Y:editing.clear();break;
            case Input::X:
                if(!editing.empty()) {
                    size_t i=editing.size()-1;
                    while(i && (static_cast<unsigned char>(editing[i])&0xc0)==0x80)--i;
                    editing.erase(i);
                }
                break;
            case Input::Play:
                if(editing.find_first_not_of(' ')==string::npos)note="Enter a seed name.";
                else {p.cfg.SetSeed(editing);dirty();isTyping=false;}
                break;
            default:break;
            }
            return Choice::Open;
        }
        auto& i=cursors[tab];
        switch(k) {
        case Input::Prev:tab=step(tab,-1,numberTabs);return Choice::Open;
        case Input::Next:tab=step(tab,1,numberTabs);return Choice::Open;
        case Input::Up:i=step(i,-1,count());return Choice::Open;
        case Input::Down:i=step(i,1,count());return Choice::Open;
        case Input::PageUp:i=std::max(0,i-visibleRows);return Choice::Open;
        case Input::PageDown:i=std::min(count()-1,i+visibleRows);return Choice::Open;
        case Input::Play:
            if(place()==Tab::History) {
                if(rows[tab].at(i)=="No saved seeds yet")return Choice::Open;
                input(Input::A);
            }
            return Choice::Begin;
        case Input::Y:p.roll();dirty();note="Rolled a new seed.";return Choice::Open;
        case Input::B:if(tab==0)return Choice::Leave;tab=0;return Choice::Open;
        default:break;
        }
        bool reset=k==Input::X;
        int delta=k==Input::Left?-1:1;
        auto& name=rows[tab].at(i);
        switch(place()) {
        case Tab::Start:
            if(k!=Input::A)break;
            switch(i) {
            case 0:return Choice::Begin;
            case 1:jump(Tab::History);break;
            case 2:p.roll();dirty();break;
            case 3:editing=p.cfg.GetSeed();letter=0;isTyping=true;break;
            case 4:jump(Tab::Keys);break;
            case 5:jump(Tab::Logic);break;
            case 6:jump(Tab::Inventory);break;
            case 7:jump(Tab::Exclusions);break;
            case 8:jump(Tab::Files);break;
            case 9:resetPrompt=true;break;
            }
            break;
        case Tab::History:
            if(k==Input::A && name!="No saved seeds yet") {
                p=Profile::load(base/"seeds"/name/"courage-profile.yaml");expected=name;
                tab=0;cursors[0]=0;note="Selected "+name+". Press Menu to open its files.";
            }
            break;
        case Tab::Files:
            if(k!=Input::A && i!=0 && i!=1 && i!=6)break;
            switch(i) {
            case 0:p.spoiler=reset?true:!p.spoiler;dirty();break;
            case 1:
                if(reset||p.plando)p.plando=false;
                else {if(p.plan.empty())p.plan=read(base/"plando.yaml",1048576);p.plando=true;}
                dirty();break;
            case 2:p.plan=read(base/"plando.yaml",1048576);p.plando=true;dirty();note="Plan loaded.";break;
            case 3:{
                auto text=firstLine(base/"SeedName.txt");
                check(text.size()<=120,"Seed names can use up to 120 bytes.");
                p.cfg.SetSeed(text);dirty();note="Seed name imported.";break;
            }
            case 4:p.permalink(read(base/"Import.txt",8192));dirty();note="Imported permalink.";checkForced();break;
            case 5:p.validate();write(base/"permalink.txt",p.cfg.GetPermalink()+"\n");note="Exported to permalink.txt.";break;
            case 6:slot=reset?1:step(slot-1,delta,20)+1;break;
            case 7:savePrompt=true;break;
            case 8:{
                auto restored=Profile::load(preset());restored.cfg.SetSeed(p.cfg.GetSeed());p=std::move(restored);
                dirty();note="Loaded preset "+to_string(slot)+".";checkForced();break;
            }
            case 9:p.validate();write(base/"latest.yaml",p.snapshot());note="Saved for your next session.";break;
            }
            break;
        case Tab::Inventory: {
            int next=reset?0:step(p.inventory()[name],delta,limits().at(name)+1);
            if(!next)p.inventory().erase(name);else p.inventory()[name]=next;
            dirty();break;
        }
        case Tab::Exclusions:
            if(reset||p.excluded().contains(name))p.excluded().erase(name);
            else p.excluded().insert(name);
            dirty();break;
        case Tab::Mix: {
            int index=reset?0:step(group(name),delta,6);
            for(auto& g:p.pools())g.remove(name);
            while(static_cast<int>(p.pools().size())<index)p.pools().emplace_back();
            if(index) {
                auto& g=*std::next(p.pools().begin(),index-1);
                g.push_back(name);g.sort();
            }
            while(!p.pools().empty()&&p.pools().back().empty())p.pools().pop_back();
            dirty();break;
        }
        default: {
            auto& opt=p.options().at(name);
            auto info=opt.GetInfo();
            opt.SetCurrentOption(reset?info->GetDefaultOptionIndex():
                step(opt.GetCurrentOptionIndex(),delta,static_cast<int>(info->GetOptions().size())));
            dirty();checkForced();break;
        }
        }
        return Choice::Open;
    }
};
} // namespace courage::setup
