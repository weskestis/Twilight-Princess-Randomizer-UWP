"""Connect the pinned upstream TP transport to its offline AP slot on Xbox."""
from pathlib import Path
import shutil
import sys
from build_integration import edit_once

def stage(upstream, headers):
    here=Path(__file__).resolve().parent
    source=upstream/'src/ap'
    for f in ['Protocol.h','SoloRoom.h']:
        shutil.copyfile(headers/f, source/f)
    shutil.copyfile(here/'TpSolo.h',source/'TpSolo.h')
    # Keeping this hook in the transport preserves the author's save, generator,
    # checks, item grants, and network implementation for all real server URLs.
    header=source/'ws_tcp.hpp'
    edit_once(header,'#include <cstdint>','#include <cstdint>\n#include <memory>\nnamespace tp_solo { class Transport; }')
    edit_once(header,'    uint64_t mHandle = 0;', '    std::shared_ptr<tp_solo::Transport> mSolo;\n    uint64_t mHandle = 0;')
    ws=source/'ws_tcp.cpp'
    edit_once(ws,'#include "ws_tcp.hpp"','#include "ws_tcp.hpp"\n#include "TpSolo.h"')
    edit_once(ws,'    auto socket = mods::net::connect', '''    if (host == "zelda-solo") {
        try {
            mSolo = std::make_shared<tp_solo::Transport>(tp_solo::folder(), mPath);
            mState = State::Open;
            mEvents.push_back({EventType::Open, {}, {}});
            return true;
        } catch (const std::exception& e) { fail(e.what()); return false; }
    }
    auto socket = mods::net::connect''')
    edit_once(ws,'void TcpWebSocket::fail(std::string reason) {','void TcpWebSocket::fail(std::string reason) {\n    mSolo.reset();')
    edit_once(ws,'void TcpWebSocket::close() {','void TcpWebSocket::close() {\n    mSolo.reset();')
    edit_once(ws,'bool TcpWebSocket::send_text(const std::string& text) {','''bool TcpWebSocket::send_text(const std::string& text) {
    if (mSolo) {
        try { mSolo->send(text); return true; }
        catch (const std::exception& e) { fail(e.what()); return false; }
    }''')
    edit_once(ws,'bool TcpWebSocket::poll(Event& out) {','''bool TcpWebSocket::poll(Event& out) {
    if (mSolo) {
        if (!mEvents.empty()) {
            out = std::move(mEvents.front()); mEvents.erase(mEvents.begin()); return true;
        }
        try {
            std::string text;
            if (!mSolo->poll(text)) return false;
            out = {EventType::Message, std::move(text), {}}; return true;
        } catch (const std::exception& e) {
            close(); out = {EventType::Closed, {}, e.what()}; return true;
        }
    }''')
    client_header=source/'ap_client.hpp'
    edit_once(client_header,'    std::string password;','    std::string password;\n    std::string expectedSeed{};')
    client=source/'ap_client.cpp'
    anchor='        mSeedName = p.value("seed_name", "");'
    edit_once(client,anchor,anchor + '''
        if (!mInfo.expectedSeed.empty() && mSeedName != mInfo.expectedSeed) {
            mLastError = "The room seed differs from the one chosen in the Zelda hub.";
            mState = State::Refused;
            mSocket.close();
            if (onDisconnected) onDisconnected(mLastError);
            return;
        }''')
    saves=source/'mode/saves.cpp'
    edit_once(saves,'#include "internal.hpp"','#include "internal.hpp"\n#include "../TpSolo.h"')
    edit_once(saves,'void* g_fileSelect = nullptr;', 'void* g_fileSelect = nullptr;\nstd::string g_hubExpectedSeed;')
    anchor='    g_client.connect({g_conn.server, g_conn.slot, g_conn.password});'
    edit_once(saves, '    g_status = "Connecting...";\n' + anchor,
              '    g_status = "Connecting...";\n    g_client.connect({g_conn.server, g_conn.slot, g_conn.password, g_hubExpectedSeed});')
    edit_once(saves,'    g_inSlot = config_string(g_cfgSlot);\n    g_inPassword.clear();','''    g_inSlot = config_string(g_cfgSlot);
    g_inPassword.clear();
    try { tp_solo::newSave(g_inServer,g_inSlot,g_inPassword,g_hubExpectedSeed); }
    catch (const std::exception& e) { g_inServer.clear(); g_status=e.what(); }''')

if __name__=='__main__': stage(Path(sys.argv[1]),Path(sys.argv[2]))
