# Cabinet

A selection screen and touch controls around the MAME 2003-Plus libretro core.

## Build the APK on GitHub
1. Make a repository whose top level is the contents of this `cabinet` folder, including `.github`.
2. Push it. Open the Actions tab and wait for "Build apps" to finish.
3. Download `Cabinet-apk` from the finished run, unzip it, copy the APK to your phone and tap it.

The build downloads the MAME core and packs it into the APK.

## Windows build
The same run makes `Cabinet-windows`. Download it, unzip it to a folder you can write to, and run
`Cabinet.exe`. No Python is needed. Windows may warn you because the app is unsigned.

## Or build it yourself (Linux or WSL)
1. Download `mame2003_plus_libretro_android.so.zip` from
   https://buildbot.libretro.com/nightly/android/latest/arm64-v8a/
2. Unzip it and save it as `libs/arm64-v8a/libmame2003_plus.so`.
3. `pip install buildozer`, then `buildozer android debug deploy run`.

## Games
Run the app once, then copy ROM zips to
`Android/data/org.example.cabinet/files/roms/`.
ROMs must suit MAME 2003-Plus (based on the 0.78 set). Use only ROMs you have the right to use.

Optional, in the same `files` folder:
- `art/<romname>.png` for cover artwork
- `titles.json`, for example `{"pacman": "Pac-Man"}`, for friendly names

## Desktop
Put the desktop core next to `main.py` (or set `MAME_CORE`) and run `python main.py`.
Put ROMs in `roms/`. Sound is Android only for now.

The core has its own licence, which does not allow commercial use.

## wxPython version (keyboard or Xbox controller, with sound)
1. `pip install wxPython pygame numpy sounddevice`
2. On Windows, download `mame2003_plus_libretro.dll.zip` from
   https://buildbot.libretro.com/nightly/windows/x86_64/latest/
   and unzip the DLL next to `wx_main.py`.
3. Put ROM zips in `roms/` and run `python wx_main.py`.

| Action | Keyboard | Xbox |
|---|---|---|
| Move | Arrows | D-pad or left stick |
| Buttons 1-6 | Z X C A S D | A B X Y LB RB |
| Coin / Start | 5 / 1 | View / Menu |
| Back to list | Esc | View + Menu together |
| Full screen | F11 | |

## MAME engines
MAME settings has **MAME engine**: *MAME 2003-Plus* (the default; ROMs from its 0.78-based set) or
*Latest MAME* (newer games, ROMs matching the current set, and slower on modest phones). Game & Watch
needs Latest MAME, plus each game's ROM zip and its MAME artwork zip in the artwork folder.
Each engine has its own settings.

## Updating engines
**Update engines** in the menu downloads the newest Latest MAME or PPSSPP engine from libretro
(a large download). **Use the built-in engines** goes back if a new one misbehaves. ROM sets may
need updating to match a newer MAME.

## Editing the touch controls
**Edit touch controls**, in MAME settings or PPSSPP settings (Android). Drag any control to move it,
use the sliders for its size and for the opacity of them all, hide it, or choose what a button does.
The tool panel starts at the bottom; drag a bare part of it to move it, or collapse it.
**Grid** shows guide lines and **Snap** lines controls up with them. Nothing is kept until
**Save & Quit**. Each engine has its own layout. **Reset** returns to the standard one.

## Settings with a controller (Android)
In MAME or PPSSPP settings, the d-pad or left stick moves up and down, left and right change a
setting, **A** selects and **B** goes back. A keyboard's arrows, Enter and Esc do the same.

## Button mapping
The first line of **MAME settings** and **PPSSPP settings** sets which button does what, for the
on-screen controls, a controller and the keyboard. The two are separate. Giving an action a button
that another one had swaps them.

## Artwork
Cabinet fetches missing covers from the LaunchBox Games Database in the background. The first
time, it downloads LaunchBox's game list (about 110 MB; use Wi-Fi). Your own pictures in the
artwork folder are used first. **Get artwork** in the menu tries again.

## Options
The side menu has **MAME settings** and **PPSSPP settings**: screen size, then the engine's own
options, each kept separately. Changes apply the next time a game starts. A few are left out because
Cabinet cannot honour them (graphics backend, VR, network addresses typed digit by digit).
Turn on MAME's "Display MAME Menu" to reach its in-game menu (DIP switches and so on).

## Picking a game
A big-screen row of covers: swipe, use the arrow keys or the pad, then tap the middle cover, press Enter or press A. The side menu (Back, Search, About, MAME settings, PPSSPP settings, ROM folder, Scan, Exit) opens from the icon or title, Esc or the Android back button, or the pad's Menu or Y button. On Windows, L and R bumpers jump ten.

## Controls on Android
On screen, laid out like a console pad: two sticks, d-pad, A B X Y, LB, RB (arcade buttons 1 to 6), LT, RT, L3, R3, and Coin, Start and End along the bottom.

A Bluetooth Xbox controller works once it is paired in Android's Bluetooth settings: View is Coin, Menu is Start, View and Menu together end the game. The on-screen controls hide while you use it; tap the picture to get them back.

## PSP games
Cabinet picks the engine from the file type: `.zip` runs in MAME, while `.iso`, `.cso`, `.chd` and
`.pbp` run on the PPSSPP core inside Cabinet, with the same controls and TV support. Keep them in the
ROM folder or a `psp` folder inside it. Nothing else needs installing. On screen, the round stick is
the PSP's analog stick, the d-pad is its d-pad, and A B X Y are Cross, Circle, Square, Triangle.
On a keyboard, I J K L move the analog stick.

PPSSPP is GPL licensed: https://github.com/hrydgard/ppsspp

## Cover art
Put `<game>.png` or `.jpg` (same name as the zip) in an `art` folder inside your ROM folder, or pick
any folder with **Artwork folder** in the side menu. MAME bezel and backdrop zips (old `.art` format,
named like the ROM) go in the chosen folder too; Cabinet hands the right one to MAME when a game starts.
In testing, bezels on upright (vertical) games appeared sideways.

## ROM folder
Tap a folder to pick it (double-tap opens it), then press USE THIS FOLDER. It is scanned straight away; SCAN looks again after you add games.

Both versions have a ROM folder button and remember your choice. On Android, the first press opens
the system page where you allow the app to reach all files; allow it, go back and press again.

## Playing on a TV (Android)
Connect the TV before or during a game. If Android offers it as a second screen, the game moves to
the TV and the phone keeps the controls. A USB-C to HDMI adapter is the surest way, on a phone that
supports video output. Casting depends on the phone and TV: some only mirror the whole screen.
Expect some lag over wireless. Sound follows Android's normal output.

## Screen size
In Options, "Original shape" (the default) keeps the game's proportions, "A bit wider" stretches the
narrow side by up to 20% to use more of the screen, and "Stretch to fill" uses all of it.
