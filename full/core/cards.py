"""Switch the game card in File Select without changing the saved PC configuration."""
from pathlib import Path


def replace(text, before, after):
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected card revision near {before[:72]!r}")
    return text.replace(before, after)


def patch(root):
    rf = root / "pc/src/shims/rf/card.cpp"
    ctrl = root / "src/m_Do/m_Do_MemCard.cpp"
    game = rf.read_text(encoding="utf-8")
    native = ctrl.read_text(encoding="utf-8")
    if "bool cr_switch_card(" in game and "bool cr_reprobe_card(" in native:
        return
    game = replace(game, "#include <cstring>", """#include <cstring>
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <filesystem>""")
    game = replace(game, "class CRMemcardBackend final : public card::MemcardBackend {",
                   r'''// A named ".gci" lookup is a read by the PC save browser. Only the
// native game's literal "gczelda2" alias follows this temporary selection.
constexpr std::string_view kSeedCards = "saves/dusklight-progress/";

bool cardNameValid(std::string_view name) {
    if (name.size() <= 4 || name.size() > 255 ||
        name.find_first_of("/\\:*?\"<>|") != std::string_view::npos) return false;
    const auto suffix = name.substr(name.size() - 4);
    return suffix[0] == '.' && (suffix[1] == 'g' || suffix[1] == 'G') &&
           (suffix[2] == 'c' || suffix[2] == 'C') && (suffix[3] == 'i' || suffix[3] == 'I');
}

std::string configuredCard() {
    std::string file = Config::paths.active_save.value;
    if (file.empty() || file == "." || file == "..") return "gczelda2.gci";
    if (!cardNameValid(file)) file += ".gci";
    return cardNameValid(file) ? file : "gczelda2.gci";
}

class CRMemcardBackend final : public card::MemcardBackend {
public:
    std::string selection;
    std::string seed;
    std::filesystem::path gamePath() const {
        const auto dir = seed.empty() ? std::string(SAVES_FOLDERNAME) : std::string(kSeedCards) + seed;
        return Paths::UserDirFolder(dir) / (selection.empty() ? configuredCard() : selection);
    }
''')
    game = replace(game, '''            fileName = Config::paths.active_save.value;
        }
        if (fileName.empty()) {
            fileName = "gczelda2";''', '''            return gamePath().string();''')
    game += r'''
extern bool cr_reprobe_card(bool exists) noexcept;
extern bool cr_valid_card_image(const unsigned char*);

bool cr_legacy_card() { return !s_backend.seed.empty(); }
const char* cr_card_hash() { return cr_legacy_card() ? s_backend.seed.c_str() : nullptr; }
const char* cr_default_card() {
    static std::string active;
    const auto current = configuredCard();
    if (active != current) active = current;
    return active.c_str();
}
const char* cr_card_file() {
    if (cr_legacy_card()) return nullptr;
    return s_backend.selection.empty() ? cr_default_card() : s_backend.selection.c_str();
}

// Invoked only on the game thread at an idle file selector. A failed probe
// must leave both the old file path and the native card state unchanged.
bool cr_switch_card(const char* relativeDirectory) {
    try {
        CRMemcardBackend candidate;
        const bool fresh = relativeDirectory && std::string_view(relativeDirectory) == ":new:";
        if (fresh) {
            // Reserve the configured name even when the default card has not
            // been created yet. The native confirmation owns file creation.
            const auto primary = configuredCard();
            for (unsigned i = 2; i != 0; ++i) {
                auto name = "Quest Logs " + std::to_string(i) + ".gci";
                if (std::equal(primary.begin(), primary.end(), name.begin(), name.end(),
                    [](unsigned char a, unsigned char b) { return std::tolower(a) == std::tolower(b); })) continue;
                candidate.selection = name;
                // Also leave behind a possible interrupted Rainfall write.
                const auto file = candidate.gamePath();
                if (std::filesystem::symlink_status(file).type() == std::filesystem::file_type::not_found &&
                    std::filesystem::symlink_status(file.string() + ".tmp").type() == std::filesystem::file_type::not_found)
                    break;
                candidate.selection.clear();
            }
            if (candidate.selection.empty()) return false;
        } else if (relativeDirectory) {
            const std::string_view path(relativeDirectory);
            if (path.starts_with(kSeedCards)) {
                const auto hash = path.substr(kSeedCards.size());
                if (hash.empty() || hash.size() > 80 || hash.back() == ' ' ||
                    hash.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 -") !=
                        std::string_view::npos) return false;
                candidate.seed.assign(hash);
                candidate.selection = "gczelda2.gci";
            } else if (path.starts_with("saves/") && cardNameValid(path.substr(6))) {
                candidate.selection.assign(path.substr(6));
            } else {
                return false;
            }
        }
        const auto file = candidate.gamePath();
        const bool exists = std::filesystem::exists(file);
        if (fresh && exists) return false;
        if (!fresh && !exists && relativeDirectory) return false;
        if (exists) {
            // Probe read-only, without invoking the game's in-place recovery.
            card::File preview;
            if (!std::filesystem::is_regular_file(file) ||
                std::filesystem::file_size(file) != card::kGciHeaderSize + 0x8000 ||
                candidate.open(0, "gczelda2", preview) != card::Result::Ok ||
                preview.size != 0x8000 || !cr_valid_card_image(preview.data.data())) return false;
        }
        s_backend.selection.swap(candidate.selection);
        s_backend.seed.swap(candidate.seed);
        if (!cr_reprobe_card(exists)) {
            s_backend.selection.swap(candidate.selection);
            s_backend.seed.swap(candidate.seed);
            return false;
        }
        std::fprintf(stderr, "File selection remounted %s card\n", cr_legacy_card() ? "legacy seed" : "standard");
        return true;
    } catch (...) {
        return false;
    }
}
'''
    native = replace(native, "#define SLOT_A 0", r'''#define SLOT_A 0

// Rainfall's PC backend is synchronous and has no per-channel mount handle.
// Keep previously selected file contents fenced off until the new LoadSync.
static bool cr_need_card_load = false;

bool cr_valid_card_image(const unsigned char* data) {
    u8 slots[SAVEFILE_SIZE];
    mDoMemCdRWm_RestoreImage(data, slots);
    for (int i = 0; i < SAVEDATA_NUM; ++i)
        if (mDoMemCdRWm_TestCheckSumGameData(slots + i * SAVEDATA_SIZE)) return true;
    return false;
}

bool cr_reprobe_card(bool exists) noexcept {
    auto& card = g_mDoMemCd_control;
    const auto oldState = card.mCardState;
    try {
        card.detach();
        card.command_attach();
        const int wanted = exists ? mDoMemCd_Ctrl_c::CARD_STATE_READY_e : mDoMemCd_Ctrl_c::CARD_STATE_NO_FILE_e;
        if (card.mCardState == wanted) {
            card.clearProbeStat();
            card.setCopyToPos(0);
            card.field_0x1fc8 = 0;
            card.mDataVersion = 0;
            for (auto& byte : card.mData) byte = 0;
            cr_need_card_load = exists;
            return true;
        }
    } catch (...) {}
    card.mCardState = oldState;
    return false;
}''')
    native = replace(native, '''            memcpy(i_buffer, &mData[i_position], i_size);
            mCardState = CARD_STATE_READY_e;''',
                     '''            memcpy(i_buffer, &mData[i_position], i_size);
            if (i_position == 0 && i_size == sizeof(mData)) cr_need_card_load = false;
            mCardState = CARD_STATE_READY_e;''')
    native = replace(native, '''        if (ret == CARD_RESULT_READY || ret == CARD_RESULT_EXIST) {''',
                     '''        // Another file may appear while the creation prompt is open.
        // Never initialize a GCI that wasn't created by this operation.
        if (ret == CARD_RESULT_EXIST) {
            cr_need_card_load = true;
            mCardState = CARD_STATE_FATAL_ERROR_e;
            field_0x1fc8 = 1;
            return;
        }
        if (ret == CARD_RESULT_READY) {
            CARDClose(&file); // Release Rainfall's creation handle before CARD_OPEN.''')
    native = replace(native, '''    memcpy(&mData[i_position], i_buffer, i_size);
    store();''', '''    if (cr_need_card_load) {
        mCardState = CARD_STATE_FATAL_ERROR_e;
        field_0x1fc8 = 1;
        return;
    }
    memcpy(&mData[i_position], i_buffer, i_size);
    store();''')
    for path, content in ((rf, game), (ctrl, native)):
        path.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    patch(Path("cr"))
