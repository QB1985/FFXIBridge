# FFXI Controller Bridge

Play **Final Fantasy XI over Steam Link / Steam Remote Play with a controller.**

Steam can't hook into FFXI (an old DirectX 8 game running inside PlayOnline), so controller input from Steam Link never reaches the game. This bridge is a small app that Steam *can* hook into: it reads the controller Steam gives it and mirrors it onto a system-wide virtual Xbox 360 controller (via the [ViGEmBus](https://github.com/nefarius/ViGEmBus) driver). FFXI then sees it like a normal plugged-in controller.

```
Steam Link controller → Steam Input → FFXI Bridge → ViGEmBus virtual pad → FFXI
```

Works with retail, Windower and Ashita.

## Install

1. Download the installer from [Releases](../../releases) and run it. It installs the ViGEmBus driver if needed.
   *Windows SmartScreen may warn because the installer isn't code-signed: click **More info → Run anyway**.*
2. Follow the setup steps below (they're also shown at the end of the install).

## Setup

1. **Add the bridge to Steam:** *Games → Add a Non-Steam Game* → `C:\Program Files\FFXI Controller Bridge\ffxi_bridge.exe`.
   If the file picker errors, add any program, then paste that path into *Properties → Target*.
2. **Controller settings:** right-click it → *Properties → Controller* → **Enable Steam Input**, layout **Gamepad**.
3. **Make FFXI use XInput:**
   - Retail / Windower: FFXI Config tool → Gamepad → enable XInput.
   - Ashita v4: in your boot profile, the last value of `padmode000` must be `1` (e.g. `padmode000 = 1,1,0,0,1,1`). Ashita overrides the Config tool.
4. **If FFXI runs as administrator, run Steam as administrator too**, otherwise Windows blocks Steam's input (even taps and clicks) from reaching it.

## Playing

1. Connect with Steam Link.
2. Launch **ffxi_bridge** from your Steam library. Check that the window shows **Steam hook: yes**, **Bridge: ON**, and the input view moves with your controller.
3. Start FFXI as usual and leave the bridge running.

## The bridge window

- **Status chips:** Steam hook, launched via Steam, admin, ViGEmBus, bridge on/off
- **Controller slots:** which XInput slots are connected, which one is the input, and which one is the bridge's own virtual pad (excluded automatically to avoid loops)
- **Input source:** Auto, or pick slot 1–4
- **Live input view:** sticks, triggers, bumpers, D-pad, face buttons
- **Bridge controls:** start/stop, virtual pad slot, updates per second, rumble passthrough, autostart (starts the virtual controller automatically only when launched from Steam, so opening the bridge at the PC never adds a second controller)

## Troubleshooting

| Symptom | Fix |
|---|---|
| Steam hook: **no** | Launch the bridge from Steam, not the Start menu/desktop. |
| Input view doesn't move | Pick a specific input slot instead of Auto; click the bridge window once to focus it. |
| Input moves, FFXI ignores it | Unplug other controllers so the virtual pad is first; re-check XInput (setup step 3). |
| Doubled / ghost inputs | Steam → Settings → Controller → turn off *Enable Steam Input for Xbox controllers*. |
| Wrong buttons in game | Your FFXI button map was made for DirectInput; remap with XInput on. |

Settings and error logs live in `%APPDATA%\FFXIControllerBridge`.

## Building from source

Requirements: Windows, Python 3, [Inno Setup 6.3+](https://jrsoftware.org/isinfo.php).

```
py -m pip install pygame-ce vgamepad pyinstaller
```

1. Download `ViGEmBus_1.22.0_x64_x86_arm64.exe` from the [ViGEmBus releases](https://github.com/nefarius/ViGEmBus/releases) and put it in `redist/`.
2. Run `build.bat`. The installer is written to `installer/`.

To run without building: `py ffxi_bridge.py`.

| File | Purpose |
|---|---|
| `ffxi_bridge.py` | The bridge app |
| `build.bat` | Builds the app (PyInstaller) and the installer (Inno Setup) |
| `FFXIBridge.iss` | Inno Setup installer script |
| `README.txt` | End-user instructions shown by the installer |

## Releases

Every push to `main` is built and published automatically by GitHub Actions (`.github/workflows/release.yml`): an installer plus a portable zip. Versions come from the `VERSION` file plus an auto-incrementing patch number (`1.0` → `v1.0.0`, `v1.0.1`, ...). Change `VERSION` to `1.1` to start `v1.1.0`. Pushes that only touch docs or the license don't trigger a release. You can also run the workflow by hand from the Actions tab.

## License

[MIT](LICENSE)

## Credits

- [ViGEmBus](https://github.com/nefarius/ViGEmBus) © Nefarius Software Solutions (BSD-3-Clause)
- [vgamepad](https://github.com/yannbouteiller/vgamepad) (MIT)
- [pygame-ce](https://github.com/pygame-community/pygame-ce) (LGPL)
