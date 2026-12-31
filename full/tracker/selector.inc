// Input is polled on the game thread while Rainfall continues pumping events.
// Wait for the opening press to release before accepting another command.
SetupInput setupKey(SDL_Gamepad* pad) {
    using I=SetupInput;
    const auto key=[&](SDL_GamepadButton k){return SDL_GetGamepadButton(pad,k);};
    const auto axis=[&](SDL_GamepadAxis a){return SDL_GetGamepadAxis(pad,a);};
    if(key(SDL_GAMEPAD_BUTTON_EAST))return I::B;
    if(key(SDL_GAMEPAD_BUTTON_SOUTH))return I::A;
    if(key(SDL_GAMEPAD_BUTTON_WEST))return I::X;
    if(key(SDL_GAMEPAD_BUTTON_NORTH))return I::Y;
    if(key(SDL_GAMEPAD_BUTTON_START))return I::Play;
    if(key(SDL_GAMEPAD_BUTTON_LEFT_SHOULDER))return I::Prev;
    if(key(SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER))return I::Next;
    if(axis(SDL_GAMEPAD_AXIS_LEFT_TRIGGER)>19000)return I::PageUp;
    if(axis(SDL_GAMEPAD_AXIS_RIGHT_TRIGGER)>19000)return I::PageDown;
    if(key(SDL_GAMEPAD_BUTTON_DPAD_UP)||axis(SDL_GAMEPAD_AXIS_LEFTY)<-20000)return I::Up;
    if(key(SDL_GAMEPAD_BUTTON_DPAD_DOWN)||axis(SDL_GAMEPAD_AXIS_LEFTY)>20000)return I::Down;
    if(key(SDL_GAMEPAD_BUTTON_DPAD_LEFT)||axis(SDL_GAMEPAD_AXIS_LEFTX)<-20000)return I::Left;
    if(key(SDL_GAMEPAD_BUTTON_DPAD_RIGHT)||axis(SDL_GAMEPAD_AXIS_LEFTX)>20000)return I::Right;
    return I::None;
}

struct FilePad {
    bool open=false,armed=false;
    SetupInput held=SetupInput::None;
    Clock::time_point repeat{},lostAt{};
    void close(){
        *this={};
        crtracker::held=Both;
        closePanel();
    }
    bool frame(){
        using I=SetupInput;
        const auto now=Clock::now();
        if(!open){
            open=true;
            renderFailed.store(false);
            blitSeen.store(false);
            lastBlit=now;
        }
        if(blitSeen.exchange(false))lastBlit=now;
        auto* pad=controller();
        if(!pad && lostAt==Clock::time_point{})lostAt=now;
        if(pad)lostAt={};
        if(renderFailed.load() || now-lastBlit>std::chrono::seconds(5) ||
           (!pad && now-lostAt>std::chrono::milliseconds(900))){
            // Allow simulation ticks to reopen a disconnected controller.
            cr_gate_abort();close();return false;
        }
        const auto physical=pad?setupKey(pad):I::None;
        I action=I::None;
        if(!pad)armed=false;
        else if(physical==I::None)armed=true;
        if(armed && physical!=held){
            action=physical;
            repeat=now+std::chrono::milliseconds(385);
        }else if(armed && physical!=I::None && physical!=I::A && physical!=I::B &&
                 physical!=I::Play && physical!=I::Y && physical!=I::X && now>=repeat){
            action=physical;
            repeat=now+std::chrono::milliseconds(physical==I::Prev||physical==I::Next?180:95);
        }
        held=physical;
        auto next=cr_gate_step(action,pad && physical==I::None);
        if(!cr_gate_busy()){close();return false;}
        if(!next){cr_gate_abort();close();return false;}
        {
            std::lock_guard<std::mutex> lock(guard);
            if(picture!=next){picture=std::move(next);++revision;}
        }
        shown.store(true);
        return true;
    }
} filePad;
