// Xbox tracker overlay. Publish immutable RGBA frames from the simulation
// thread and compose in Rainfall's existing final GPU pass. No second window,
// duplicate controller owner, rendering assets, or changes to the save file.
#include "panel.hpp"
#include "../settings/settings.hpp"

extern bool cr_gate_busy();
extern void cr_gate_abort();
extern std::shared_ptr<const crtracker::Panel> cr_gate_step(SetupInput,bool);
#include <SDL3/SDL_gamepad.h>
#include <SDL3/SDL_gpu.h>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <mutex>

bool cr_tracker_ready();

namespace crtracker {
namespace {
std::mutex guard;
std::shared_ptr<const Panel> picture;
std::atomic<bool> shown{false}, renderFailed{false};
std::atomic<bool> blitSeen{false};
std::uint64_t revision = 0;
Snapshot info;
Position pos;
bool closing = false;
using Clock = std::chrono::steady_clock;
Clock::time_point nextRepeat{}, releaseBy{}, lastBlit{};
enum Key : unsigned {
    Up=1, Down=2, Left=4, Right=8, X=16, B=32, Both=64, LB=128, RB=256, Stick=512,
    Disconnected=1024
};
unsigned held=0;
SDL_Gamepad* controller() {
    // Rainfall owns and hotplugs the SDL gamepads. Use the first one
    // already opened by the engine and retain only the numeric instance ID.
    static SDL_JoystickID padId = 0;
    SDL_Gamepad* pad = padId ? SDL_GetGamepadFromID(padId) : nullptr;
    if (padId && (!pad || !SDL_GamepadConnected(pad))) {
        padId=0;
        return nullptr;
    }
    if (!pad) {
        int count=0;
        auto* pads=SDL_GetGamepads(&count);
        for (int i=0; pads && i<count && !pad; ++i) {
            pad=SDL_GetGamepadFromID(pads[i]);
            if (pad && SDL_GamepadConnected(pad)) padId=pads[i];
            else pad=nullptr;
        }
        SDL_free(pads);
    }
    return pad;
}
unsigned buttons() {
    auto* pad=controller();
    if (!pad) return Disconnected;
    auto key=[&](SDL_GamepadButton k){ return SDL_GetGamepadButton(pad,k); };
    bool l=key(SDL_GAMEPAD_BUTTON_LEFT_STICK), r=key(SDL_GAMEPAD_BUTTON_RIGHT_STICK);
    unsigned result=(l && r ? unsigned(Both) : 0u) | (l || r ? unsigned(Stick) : 0u);
    if (!shown.load(std::memory_order_relaxed)) return result;
    if (key(SDL_GAMEPAD_BUTTON_DPAD_UP)) result |= Up;
    if (key(SDL_GAMEPAD_BUTTON_DPAD_DOWN)) result |= Down;
    if (key(SDL_GAMEPAD_BUTTON_DPAD_LEFT)) result |= Left;
    if (key(SDL_GAMEPAD_BUTTON_DPAD_RIGHT)) result |= Right;
    if (key(SDL_GAMEPAD_BUTTON_WEST)) result |= X;
    if (key(SDL_GAMEPAD_BUTTON_EAST)) result |= B;
    if (key(SDL_GAMEPAD_BUTTON_LEFT_SHOULDER)) result |= LB;
    if (key(SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER)) result |= RB;
    return result;
}
void closePanel() {
    shown.store(false);
    closing=false;
    std::lock_guard<std::mutex> lock(guard);
    picture.reset();
}
#include "selector.inc"
void redraw() {
    auto p=std::make_shared<Panel>();
    p->draw(info,pos);
    {
        std::lock_guard<std::mutex> lock(guard);
        picture=std::move(p);
        ++revision;
    }
    shown.store(true);
}

bool poll(bool gameplay) {
    if (!gameplay || !enabled()) {
        if (shown.load()) closePanel();
        return false;
    }
    auto now=Clock::now();
    auto frame=buttons();
    if (frame==Disconnected) {
        // The engine may need a simulation tick to open a replacement
        // controller. Require a fresh stick press after reconnecting.
        held=Both;
        if (shown.load()) closePanel();
        return false;
    }
    auto pressed=frame & ~held;
    held=frame;
    if (!shown.load()) {
        if (!(pressed & Both) || !cr_tracker_ready()) return false;
        renderFailed.store(false);
        info=snapshot();
        if (info.regions.empty()) return false;
        pos.step(info,0,0,false);
        blitSeen.store(false);
        lastBlit=Clock::now();
        redraw();
        return true;
    }
    // Missing swapchains may bypass the compositor callback entirely.
    // Never keep the simulation suspended behind an invisible panel.
    if (blitSeen.exchange(false)) lastBlit=now;
    if (renderFailed.load() || !cr_tracker_ready() || now-lastBlit>=std::chrono::seconds(2)) {
        closePanel();
        return false;
    }
    if (!closing && (pressed & (B | Both))) {
        closing=true;
        releaseBy=now+std::chrono::milliseconds(450);
    }
    if (closing) {
        if (!frame || now>=releaseBy) { closePanel(); return false; }
        return true;
    }
    // No game ticks run while displayed, so acquisition bits are stable.
    // Capture a fresh snapshot every time the panel is opened.
    constexpr unsigned directions=Up|Down|Left|Right;
    if (pressed & directions) nextRepeat=now+std::chrono::milliseconds(355);
    else if ((frame & directions) && now>=nextRepeat) {
        pressed |= frame & directions;
        nextRepeat=now+std::chrono::milliseconds(125);
    }
    if (pressed & (directions|X|LB|RB)) {
        int dy=int(bool(pressed & Down))-int(bool(pressed & Up));
        int dx=int(bool(pressed & Right))-int(bool(pressed & Left));
        if (pressed & (LB|RB)) {
            // Jump to the first province or dungeon, or wrap to the other half.
            int at=pos.region;
            if (pressed & RB) dy=(at<6 ? 6 : 0)-at;
            else dy=(at==0 || at>6 ? 6 : 0)-at;
        }
        pos.step(info,dy,dx,pressed & X);
        redraw();
    }
    return true;
}

struct Surface {
    SDL_GPUTexture* tex = nullptr;
    SDL_GPUTransferBuffer* transfer = nullptr;
    std::uint64_t uploaded = 0;

    bool paint(SDL_GPUDevice* device, SDL_GPUCommandBuffer* cmd,
               SDL_GPUTexture* destination, int w, int h) {
        std::shared_ptr<const Panel> buffer;
        std::uint64_t version;
        {
            std::lock_guard<std::mutex> lock(guard);
            buffer = picture;
            version = revision;
        }
        if (!buffer) return true;
        if (!tex) {
            SDL_GPUTextureCreateInfo t{};
            t.type = SDL_GPU_TEXTURETYPE_2D;
            t.format = SDL_GPU_TEXTUREFORMAT_R8G8B8A8_UNORM;
            t.usage = SDL_GPU_TEXTUREUSAGE_SAMPLER;
            t.width=width; t.height=height; t.layer_count_or_depth=1; t.num_levels=1;
            tex=SDL_CreateGPUTexture(device,&t);
            if (!tex) return false;
        }
        if (!transfer) {
            SDL_GPUTransferBufferCreateInfo b{};
            b.usage=SDL_GPU_TRANSFERBUFFERUSAGE_UPLOAD;
            b.size=sizeof(buffer->pixels);
            transfer=SDL_CreateGPUTransferBuffer(device,&b);
            if (!transfer) return false;
        }
        if (version != uploaded) {
            auto* dest=SDL_MapGPUTransferBuffer(device, transfer, true);
            if (!dest) return false;
            std::memcpy(dest,buffer->pixels.data(),sizeof(buffer->pixels));
            SDL_UnmapGPUTransferBuffer(device,transfer);
            auto* pass=SDL_BeginGPUCopyPass(cmd);
            if (!pass) return false;
            SDL_GPUTextureTransferInfo src{};
            src.transfer_buffer=transfer;
            src.pixels_per_row=width;
            src.rows_per_layer=height;
            SDL_GPUTextureRegion dst{};
            dst.texture=tex; dst.w=width; dst.h=height; dst.d=1;
            SDL_UploadToGPUTexture(pass,&src,&dst,true);
            SDL_EndGPUCopyPass(pass);
            uploaded=version;
        }
        SDL_GPUBlitInfo blit{};
        blit.source.texture=tex; blit.source.w=width; blit.source.h=height;
        blit.destination.texture=destination;
        const auto targetW=(std::min)(w,h*16/9), targetH=(std::min)(h,w*9/16);
        blit.destination.x=(w-targetW)/2; blit.destination.y=(h-targetH)/2;
        blit.destination.w=targetW; blit.destination.h=targetH;
        blit.filter=SDL_GPU_FILTER_LINEAR;
        blit.load_op=SDL_GPU_LOADOP_CLEAR;
        blit.clear_color.a=1.0f;
        SDL_BlitGPUTexture(cmd,&blit);
        return true;
    }

    void free(SDL_GPUDevice* device) {
        if (tex) SDL_ReleaseGPUTexture(device,tex);
        if (transfer) SDL_ReleaseGPUTransferBuffer(device,transfer);
        *this={};
    }
} surface;
}
} // namespace crtracker

extern "C" bool cr_tracker_frame(bool gameplay) {
    try {
        if(cr_gate_busy())return crtracker::filePad.frame();
        return crtracker::poll(gameplay);
    }
    catch (const std::exception& e) {
        std::fprintf(stderr,"Tracker error: %s\n", e.what());
        if(cr_gate_busy())cr_gate_abort();
        crtracker::filePad.close();
        return false;
    }
}
extern "C" void cr_tracker_blit(SDL_GPUDevice* device, SDL_GPUCommandBuffer* cmd,
                                SDL_GPUTexture* dest, int width, int height) {
    if (!crtracker::shown.load() || !device || !cmd || !dest || width<16 || height<9) return;
    if (!crtracker::surface.paint(device,cmd,dest,width,height)) {
        std::fprintf(stderr,"Tracker drawing failed: %s\n",SDL_GetError());
        crtracker::renderFailed.store(true);
    } else crtracker::blitSeen.store(true);
}
extern "C" void cr_tracker_release(SDL_GPUDevice* device) {
    if (crtracker::shown.load()) crtracker::renderFailed.store(true);
    if (device) crtracker::surface.free(device);
}
