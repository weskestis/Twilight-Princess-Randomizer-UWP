    // Rainfall pumps SDL on the game thread. Reserve Xbox View before rebind
    // capture, even while a text field is focused. Menu stays mapped to Start.
    bool Overlay::handleXboxEvent(void *event) {
        const auto *ev = static_cast<const SDL_Event *>(event);
        if (!ev)
            return false;

        if (ev->type == SDL_EVENT_GAMEPAD_REMOVED) {
            if (ev->gdevice.which == viewHeldBy_)
                viewHeldBy_ = 0;
            if (ev->gdevice.which == menuPad_) {
                menuPad_ = 0;
                if (visible_ && phase() == Phase::Game)
                    closeMenu();
                else if (visible_)
                    releasePad_ = true;
            }
            return false; // Rainfall must clear the old slot.
        }

        if (ev->type == SDL_EVENT_WINDOW_FOCUS_LOST || ev->type == SDL_EVENT_WILL_ENTER_BACKGROUND) {
            viewHeldBy_ = 0;
            releasePad_ = visible_;
            return false;
        }

        if (ev->type != SDL_EVENT_GAMEPAD_BUTTON_DOWN && ev->type != SDL_EVENT_GAMEPAD_BUTTON_UP)
            return false;

        const bool down = ev->type == SDL_EVENT_GAMEPAD_BUTTON_DOWN;
        if (visible_ && down)
            menuPad_ = ev->gbutton.which;
        if (ev->gbutton.button != SDL_GAMEPAD_BUTTON_BACK)
            return false;
        if (cr_gate_busy()) { viewHeldBy_ = 0; return true; }
        if (!down) {
            if (viewHeldBy_ == ev->gbutton.which)
                viewHeldBy_ = 0;
            return true;
        }

        if (viewHeldBy_ != 0)
            return true;
        viewHeldBy_ = ev->gbutton.which;
        if (phase() != Phase::Game) {
            // Boot/error screens still handle Escape, but do not forward the
            // down event to the game when its corresponding up is reserved.
            processEvent(event);
            return true;
        }

        if (visible_) {
            closeMenu();
        } else {
            menuPad_ = ev->gbutton.which;
            if (::Config::game.creact_mode.value == CREACT_DISABLED)
                ::Config::game.creact_mode.value = CREACT_BOOT_SKIP;
            if (host_) {
                openMenu(kPauseScreen);
            } else if (!config_.assetsRoot.empty()) {
                // Reuse syncCreactMode's deferred /pause route after a
                // disabled config or a failed host session. Never block
                // gameplay until a live host actually opens the menu.
                creactMode_ = -1;
            }
        }
        return true;
    }

    // Creact retains a D-pad repeat and right-stick scroll velocity when
    // hidden. Drain these outside the JS callback that requested the close.
    void Overlay::releaseMenuPad() {
        if (!std::exchange(releasePad_, false))
            return;
        stickNavigation_ = {};
        if (!host_)
            return;

        const std::lock_guard<std::mutex> lock(hostMutex_);
        host_->setOpen(true);
        creact_event release{};
        release.type = CREACT_EVENT_GAMEPAD_BUTTON_UP;
        release.data.gamepad.axis = CREACT_GAMEPAD_AXIS_INVALID;
        for (int button : {CREACT_GAMEPAD_BUTTON_DPAD_UP, CREACT_GAMEPAD_BUTTON_DPAD_DOWN,
                           CREACT_GAMEPAD_BUTTON_DPAD_LEFT, CREACT_GAMEPAD_BUTTON_DPAD_RIGHT}) {
            release.data.gamepad.button = button;
            host_->handleEvent(release);
        }
        release.type = CREACT_EVENT_GAMEPAD_AXIS;
        release.data.gamepad.button = CREACT_GAMEPAD_BUTTON_INVALID;
        for (int axis : {CREACT_GAMEPAD_AXIS_RIGHTX, CREACT_GAMEPAD_AXIS_RIGHTY}) {
            release.data.gamepad.axis = axis;
            host_->handleEvent(release);
        }
        host_->setOpen(wantsHost());
    }

    void Overlay::onEvent(void *sdlEvent) {
        Overlay &self = overlay();
        self.releaseMenuPad();
        if (self.handleXboxEvent(sdlEvent))
            return;
        // Text entry owns keyboard input only. Gamepad releases, hotplug
        // and axis centering must keep reaching the gated game source.
        const auto *ev = static_cast<const SDL_Event *>(sdlEvent);
        const bool padEvent = ev && (ev->type == SDL_EVENT_GAMEPAD_ADDED ||
            ev->type == SDL_EVENT_GAMEPAD_REMOVED || ev->type == SDL_EVENT_GAMEPAD_BUTTON_DOWN ||
            ev->type == SDL_EVENT_GAMEPAD_BUTTON_UP || ev->type == SDL_EVENT_GAMEPAD_AXIS_MOTION);
        if (self.chainedOnEvent_ && (!self.textCapture_ || padEvent))
            self.chainedOnEvent_(sdlEvent);
        self.processEvent(sdlEvent);
    }
