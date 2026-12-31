"""Small portability guards for the pinned 1.0.6 generator sources only."""
from pathlib import Path
import sys

def transform(path, text):
    def edit(old,new):
        nonlocal text
        if new in text:return
        if text.count(old)!=1:
            raise RuntimeError(f'{path}: expected one {old!r} anchor')
        text=text.replace(old,new)
    if path.name=='entrance_shuffle.cpp':
        # Mirror Chamber is normally a follower of the Arbiter's Grounds boss
        # door. A failed mixed-pool candidate temporarily redirected it. On a
        # subsequent cave placement no boss override runs, so the follower must
        # be restored here, including any existing independent boss shuffle.
        edit('''mirrorToAG->Disconnect();
                mirrorToAG->SetReplaces(nullptr);''',
             '''mirrorToAG->Disconnect();
                auto originalBoss = entrance->GetBossEntrance();
                if (!originalBoss || !originalBoss->GetConnectedArea()) {
                    throw std::runtime_error("Cannot restore the Mirror Chamber boss entrance. Try a different seed.");
                }
                mirrorToAG->Connect(originalBoss->GetConnectedArea());
                mirrorToAG->SetReplaces(originalBoss->GetReplaces());
                mirrorToAG->SetShuffled(originalBoss->IsShuffled());''')
    if path.name=='hints.cpp':
        # Mixed, decoupled boss doors can make a dungeon a required route
        # without giving it a local goal. Keep the required flag and the
        # final goal, but never send a null location to GeneratePathHints.
        edit('''if (dungeon->IsRequired()) {
                    world->AddGoalLocation(dungeon->GetGoalLocation());''',
             '''if (dungeon->IsRequired() && dungeon->GetGoalLocation()) {
                    world->AddGoalLocation(dungeon->GetGoalLocation());''')
        # A full pass over every candidate without any assignment cannot
        # change the remaining signs. Retrying that pass forever hangs.
        start='while (!availableHintSigns.empty()) {'
        edit(start,'size_t rejectedInSequence = 0;\n        '+start)
        failed='if (chosenSign == nullptr) {'
        edit(failed,failed+'''
                if (++rejectedInSequence >= hints.size()) {
                    throw std::runtime_error("Cannot fill the remaining hint signs without repeating a hint. Try fewer hints.");
                }''')
        append='hintSignHints[chosenSign].push_back(hint);'
        edit(append,'rejectedInSequence = 0;\n            '+append)
    if path.name=='text.cpp':
        # A final line without a newline needs space too. The previous count
        # could allocate two segments then try to write a third during hints.
        edit('''auto curTextSplitAmount = static_cast<size_t>(std::ceil(numNewLines / mNewLinesPerMessage));''',
             '''if (!entry.str.empty() && entry.str.back() != '\\n') ++numNewLines;
                const size_t box = &entry == &mEntries[JAPANESE] ? mLinesPerBoxJP : mLinesPerBox;
                const size_t capacity = std::max(box, mNewLinesPerMessage / box * box);
                auto curTextSplitAmount = static_cast<size_t>(std::ceil(numNewLines / capacity));''')
        edit('''auto newLinesPerMessage  = static_cast<size_t>(std::ceil(numNewLines / numTextObjects));''',
             '''if (!textEntry.str.empty() && textEntry.str.back() != '\\n') ++numNewLines;
                auto newLinesPerMessage  = static_cast<size_t>(std::ceil(numNewLines / numTextObjects));''')
        edit('splitText.assign(splitText.begin() + 1, splitText.end());',
             'splitText.erase(splitText.begin());')
    if path.name=='dungeon.cpp':
        # Some dungeons lack one or more key types. A retry can reuse an old
        # allocation, so initialize every optional pointer at construction.
        edit('_name(name), _world(world) {}',
             '''_name(name), _world(world),
        _smallKey(nullptr), _bigKey(nullptr), _compass(nullptr), _dungeonMap(nullptr),
        _startingArea(nullptr), _goalLocation(nullptr) {}''')
    if path.name=='world.cpp':
        # items.yaml calls Hyrule Castle's map a second compass. Correct the
        # loaded fields, since the pinned YAML is already in resources.cpp.
        fields='auto dungeonMap = itemNode["Dungeon Map"].as<std::string>("");'
        edit(fields,fields+'''
            if (name == "Hyrule Castle Dungeon Map" && dungeonCompass == "Hyrule Castle" && dungeonMap.empty()) {
                dungeonMap = dungeonCompass;
                dungeonCompass.clear();
            }''')
        anchor='auto parentRegions = exit->GetParentArea()->GetHintRegions();'
        edit(anchor,'''if (!exit || !exit->GetParentArea() || !exit->GetConnectedArea()) {
                    throw std::runtime_error("Entrance shuffle left a disconnected route in " + areaName +
                        ". Choose a different seed or entrance pool.");
                }
                '''+anchor)
    if path.name=='config.cpp':
        # Empty mixed pools must serialize as a list so both the official reader
        # and the controller preset reader retain higher-numbered pool IDs.
        edit('out[MIXED_ENTRANCE_POOLS].push_back({});',
             'out[MIXED_ENTRANCE_POOLS].push_back(YAML::Node(YAML::NodeType::Sequence));')
    return text

def patch(generator):
    for name in ['logic/hints.cpp','utility/text.cpp','logic/dungeon.cpp','logic/entrance_shuffle.cpp','logic/world.cpp','seedgen/config.cpp']:
        path=generator/name
        path.write_text(transform(path,path.read_text(encoding='utf-8')),encoding='utf-8')

if __name__=='__main__':
    patch(Path(sys.argv[1]) if len(sys.argv)>1 else Path('crgen/dusklight-randomizer/generator'))
