# Courage Reborn for Xbox Dev Mode

This experimental x64 UWP port of [Courage Reborn 1.0.0](https://github.com/Linifadomra/Courage-Reborn/releases/tag/1.0.0) includes an adaptation of [Twilit Realm Randomizer 1.0.6](https://github.com/TwilitRealm/dusklight-randomizer/tree/1f24e81303536db4b77f49d057a8ec1f11162000) from Dusklight 2.0.4. The randomizer runs inside Courage Reborn. This is an unofficial port.

The [0.3.7.1 prerelease](https://github.com/weskestis/Twilight-Princess-Randomizer-UWP/releases/tag/courage-reborn-xbox-0.3.7.1) contains the installer, x64 VCLibs dependency and setup instructions. It requires your own US GameCube disc image. No disc image or extracted game files are included.

**Back up LocalState before installing.** Update in place. The 0.3.7.1 build includes the [GCESFA archive name fix](https://github.com/Linifadomra/gcesfa/pull/57) for the crash when entering file selection. Keep saves from 0.3.4.0. Start a new randomized file if upgrading from an older build. Versions before 0.3.4.0 could set incorrect door, chest and scene flags when creating a file. The fix does not repair those flags in existing saves.

## Play

1. Use Xbox Device Portal to install the MSIX and select the APPX as its dependency. Set the app type to Game in Dev Home.
2. Place your own disc image under the app's LocalState/Games directory. If you already imported it, leave it in place.
3. Press Menu or A at the title, then Continue if shown. Choose an empty file for **Ordinary game**, **Randomizer**, or **Use a saved seed**. LB and RB switch settings tabs. Menu generates the world. Name your character as usual.
4. To continue a randomized quest log, select it and press Start in the file menu. Its seed loads automatically from the matching saved profile. New regular and randomized files can share the same card.
5. **Older saves** remain in place. Press **Y** on the three quest logs to open **More saves**, then choose the original seed or custom card and select the original slot. Select **Main quest logs** to switch back. **New save card** adds three slots if yours are full. Use **Return to Title** to switch games without restarting the app.
6. Click both sticks for the tracker during randomized play. **View** opens the Courage Reborn overlay. Use the left stick or D-pad, A, B and LB/RB. Press View to resume.

Preserve both `LocalState/saves` and `LocalState/DusklightCR` when backing up. Keep each seed profile with its files. Loading stops if a required profile is missing or mismatched. Older builds cannot recognize the new mixed-slot format.

The idle opening now repeats in place of the intro trailer. To test high frame rates, set Xbox output to 120 Hz, open System Settings from the View menu and select 120 FPS, VSync Off and FPS Counter. Check performance during gameplay with the menu closed. VSync Off requests interval zero and falls back to synchronized presentation if the system rejects it. The counter measures game frames over half-second intervals. When available, the HDMI mode appears in `LocalState/logs/boot.log`. The title loop and sustained frame rate need testing on physical hardware.

The overlay initializes before handling the first View press, including when the first frame takes longer than expected. This update includes the menu styles and font metadata missing from the initial packaging list. It also aligns the minimap background and crops the outer 1/256 of its texture width to address a vertical line at 4K. Xbox uses Device Portal for files and updates. The desktop mod downloader, native code mods and upload services are disabled. The map correction still needs console confirmation.

See [the full installation guide](full/package/Install.txt) for seed selection, progression rules, backups and controls. The release has not been tested through a complete Xbox playthrough.

## Build

The [Windows workflow](.github/workflows/courage-xbox.yml) fetches pinned upstream sources and builds the port in D:/cx with the Visual Studio 2022 Windows Store toolchain. It tests generated shaders, validates the x64 AppContainer, checks the signature and dependency, and limits the installer to an explicit set of files. A separate job takes only the clean release artifacts. No disc image is needed for compilation.

The [host port](port), [randomizer integration](full) and [generator setup](native/live) live on this branch. Upstream notices are included in the package. The settings menu, save handling, controller tracker and game callbacks are adapted for this port. Generated layouts can differ from the original desktop version.
