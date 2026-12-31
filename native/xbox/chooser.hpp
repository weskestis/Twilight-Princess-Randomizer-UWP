#pragma once

// Called exactly once by SDL_RunApp on the WinRT CoreWindow thread.
// The system supplies the controller UI. Courage has not started SDL yet,
// and the game gets the first and only swap chain on this window.
#include <cstdint>
#include <windows.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Gaming.Input.h>
#include <winrt/Windows.UI.Core.h>
#include <winrt/Windows.UI.Popups.h>

namespace xbox_mode_picker {
    // Holding a face button during launch also works if the native dialog
    // is unavailable on a particular Dev Mode OS build.
    inline int shortcut() noexcept {
        using namespace winrt::Windows::Gaming::Input;
        try {
            const auto pads = Gamepad::Gamepads();
            for (std::uint32_t i = 0; i < pads.Size(); ++i) {
                auto held = pads.GetAt(i).GetCurrentReading().Buttons;
                if ((held & GamepadButtons::Y) != GamepadButtons::None) return 1;
                if ((held & GamepadButtons::X) != GamepadButtons::None) return 0;
            }
        } catch (...) {
            // Controller disconnected while reading the live gamepad list.
        }
        return -1;
    }

    inline void releaseButtons(const winrt::Windows::UI::Core::CoreDispatcher& dispatcher) {
        using namespace winrt::Windows::Gaming::Input;
        using namespace winrt::Windows::UI::Core;
        // Avoid passing a held confirmation press straight to the title menu.
        // A stuck button or a lost device must never block game startup.
        const auto start = GetTickCount64();
        while (GetTickCount64() - start < 350) {
            bool pressed = false;
            try {
                const auto pads = Gamepad::Gamepads();
                for (std::uint32_t i = 0; i < pads.Size(); ++i) {
                    auto held = pads.GetAt(i).GetCurrentReading().Buttons;
                    if ((held & (GamepadButtons::A | GamepadButtons::X | GamepadButtons::Y))
                        != GamepadButtons::None) {
                        pressed = true;
                        break;
                    }
                }
            } catch (...) { return; }
            if (!pressed) return;
            dispatcher.ProcessEvents(CoreProcessEventsOption::ProcessAllIfPresent);
            SleepEx(12, FALSE);
        }
    }
}

// 0 = Courage Reborn, 1 = Courage Reborn with the Randomizer mod, -1 = return to Xbox.
inline int chooseMode() noexcept {
    using namespace winrt::Windows::Foundation;
    using namespace winrt::Windows::UI::Core;
    using namespace winrt::Windows::UI::Popups;
    using namespace xbox_mode_picker;
    bool closing = false;
    int chosen = -1;
    try {
        auto window = CoreWindow::GetForCurrentThread();
        if (!window) return shortcut() == 1 ? 1 : 0;
        const auto queue = window.Dispatcher();
        auto closed = window.Closed(winrt::auto_revoke, [&](auto const&, auto const&) {
            closing = true;
        });

        // SDL activates the CoreWindow in the activation event, which can
        // still be pending when the bootstrap callback is first entered.
        const auto start = GetTickCount64();
        do {
            queue.ProcessEvents(CoreProcessEventsOption::ProcessAllIfPresent);
            if (closing) return -1;
            chosen = shortcut();
            if (chosen >= 0) break;
            if (window.Visible() && GetTickCount64() - start >= 180) break;
            SleepEx(12, FALSE);
        } while (GetTickCount64() - start < 1000);

        if (chosen < 0) {
            MessageDialog prompt(
                L"Use the D-pad to choose, then press A. Your regular saves stay separate.",
                L"Choose a game mode");
            const auto commands = prompt.Commands();
            commands.Append(UICommand(L"Courage Reborn"));
            commands.Append(UICommand(L"Randomizer mod"));
            commands.Append(UICommand(L"Exit"));
            prompt.DefaultCommandIndex(0);
            prompt.CancelCommandIndex(2);
            auto result = prompt.ShowAsync();
            // Never call .get() on the UI thread. Keep dispatching activation,
            // suspend/resume and the system-owned controller input instead.
            while (result.Status() == winrt::Windows::Foundation::AsyncStatus::Started) {
                queue.ProcessEvents(CoreProcessEventsOption::ProcessAllIfPresent);
                if (closing) {
                    result.Cancel();
                    return -1;
                }
                SleepEx(12, FALSE);
            }
            if (result.Status() == winrt::Windows::Foundation::AsyncStatus::Canceled) return -1;
            auto command = result.GetResults();
            if (!command) return -1;
            if (command.Label() == L"Exit") return -1;
            chosen = command.Label() == L"Randomizer mod" ? 1 : 0;
        }
        releaseButtons(queue);
        return closing ? -1 : chosen;
    } catch (...) {
        if (closing) return -1;
        if (chosen >= 0) return chosen;
        OutputDebugStringW(L"Mode dialog unavailable. Hold Y at launch for Randomizer.\n");
        return shortcut() == 1 ? 1 : 0;
    }
}
