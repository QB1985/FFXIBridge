"""
FFXI Controller Bridge for Steam Link
=====================================

Steam can't hook into FFXI, so Steam Link's controller never reaches the game.
This program is something Steam *can* hook into. Launch it from Steam (as a
non-Steam game) and it will:

  1. Read the controller Steam feeds into this process (via XInput).
  2. Mirror it onto a system-wide virtual Xbox 360 controller (ViGEmBus),
     which FFXI reads like a normal plugged-in controller.
  3. Optionally pass rumble from FFXI back to your controller.

Requirements (Windows):
    pip install pygame vgamepad
    (vgamepad's installer offers to install the ViGEmBus driver - accept it)

Run:
    pythonw ffxi_bridge.py      (no console window)
    python  ffxi_bridge.py      (with console, for debugging)
"""

import ctypes
import json
import os
import sys
import time
import traceback
from ctypes import wintypes

if sys.platform != "win32":
    print("This bridge only runs on Windows.")
    sys.exit(1)

# Only initialise the parts of SDL we need. We deliberately do NOT start SDL's
# joystick subsystem: input is read through XInput so Steam's hook supplies it.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

try:
    import vgamepad as vg
    VG_IMPORT_ERROR = None
except Exception as exc:  # missing package or ViGEmClient DLL problem
    vg = None
    VG_IMPORT_ERROR = str(exc)

APP_VERSION = "1.0.1"
APP_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
# Settings and logs live in %APPDATA% so they're writable when the app is
# installed under Program Files.
DATA_DIR = os.path.join(os.environ.get("APPDATA") or APP_DIR, "FFXIControllerBridge")
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except OSError:
    DATA_DIR = APP_DIR
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
ERROR_LOG_PATH = os.path.join(DATA_DIR, "error.log")

# --------------------------------------------------------------------------
# XInput
# --------------------------------------------------------------------------


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", XINPUT_GAMEPAD)]


class XINPUT_VIBRATION(ctypes.Structure):
    _fields_ = [("wLeftMotorSpeed", wintypes.WORD), ("wRightMotorSpeed", wintypes.WORD)]


BTN = {
    "DUP": 0x0001, "DDOWN": 0x0002, "DLEFT": 0x0004, "DRIGHT": 0x0008,
    "START": 0x0010, "BACK": 0x0020, "LS": 0x0040, "RS": 0x0080,
    "LB": 0x0100, "RB": 0x0200, "A": 0x1000, "B": 0x2000, "X": 0x4000, "Y": 0x8000,
}


class XInput:
    def __init__(self):
        self.dll = None
        self.name = None
        # Loaded at runtime, after Steam has injected, so Steam's hook applies.
        for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                self.dll = ctypes.WinDLL(name)
                self.name = name
                break
            except OSError:
                continue
        if self.dll is None:
            raise RuntimeError("No XInput DLL found on this system.")
        self._get = self.dll.XInputGetState
        self._get.argtypes = [wintypes.DWORD, ctypes.POINTER(XINPUT_STATE)]
        self._get.restype = wintypes.DWORD
        self._set = self.dll.XInputSetState
        self._set.argtypes = [wintypes.DWORD, ctypes.POINTER(XINPUT_VIBRATION)]
        self._set.restype = wintypes.DWORD

    def get(self, slot):
        state = XINPUT_STATE()
        if self._get(slot, ctypes.byref(state)) == 0:
            return state
        return None

    def set_rumble(self, slot, left, right):
        vib = XINPUT_VIBRATION(left, right)
        self._set(slot, ctypes.byref(vib))


# --------------------------------------------------------------------------
# Environment checks
# --------------------------------------------------------------------------

_k32 = ctypes.windll.kernel32
_k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_k32.GetModuleHandleW.restype = wintypes.HMODULE


def steam_hooked():
    for name in ("GameOverlayRenderer64.dll", "GameOverlayRenderer.dll"):
        if _k32.GetModuleHandleW(name):
            return True
    return False


def launched_by_steam():
    return any(os.environ.get(k) for k in ("SteamGameId", "SteamAppId", "SteamClientLaunch"))


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# --------------------------------------------------------------------------
# Virtual pad (ViGEmBus)
# --------------------------------------------------------------------------


class VirtualPad:
    def __init__(self):
        self.pad = None
        self.rumble = (0, 0)  # (large, small) 0-255, written by ViGEm thread
        self._use_report = True

    @property
    def running(self):
        return self.pad is not None

    def start(self):
        if vg is None:
            raise RuntimeError(f"vgamepad is not available: {VG_IMPORT_ERROR}")
        self.pad = vg.VX360Gamepad()
        self.pad.reset()
        self.pad.update()
        self.rumble = (0, 0)
        try:
            self.pad.register_notification(callback_function=self._on_rumble)
        except Exception:
            pass

    def _on_rumble(self, client, target, large_motor, small_motor, led_number, user_data):
        self.rumble = (int(large_motor), int(small_motor))

    def send(self, gp):
        if self._use_report:
            try:
                rep = self.pad.report
                rep.wButtons = gp.wButtons
                rep.bLeftTrigger = gp.bLeftTrigger
                rep.bRightTrigger = gp.bRightTrigger
                rep.sThumbLX = gp.sThumbLX
                rep.sThumbLY = gp.sThumbLY
                rep.sThumbRX = gp.sThumbRX
                rep.sThumbRY = gp.sThumbRY
                self.pad.update()
                return
            except AttributeError:
                self._use_report = False
        # Fallback: public vgamepad API.
        p = self.pad
        for bit in BTN.values():
            b = vg.XUSB_BUTTON(bit)
            if gp.wButtons & bit:
                p.press_button(button=b)
            else:
                p.release_button(button=b)
        p.left_trigger(value=gp.bLeftTrigger)
        p.right_trigger(value=gp.bRightTrigger)
        p.left_joystick(x_value=gp.sThumbLX, y_value=gp.sThumbLY)
        p.right_joystick(x_value=gp.sThumbRX, y_value=gp.sThumbRY)
        p.update()

    def neutral(self):
        if self.pad:
            self.pad.reset()
            self.pad.update()

    def stop(self):
        if not self.pad:
            return
        try:
            self.pad.unregister_notification()
        except Exception:
            pass
        try:
            self.neutral()
        except Exception:
            pass
        self.pad = None  # vgamepad removes the device when the object is freed
        self.rumble = (0, 0)


# --------------------------------------------------------------------------
# UI helpers
# --------------------------------------------------------------------------

W, H = 860, 520
BG = (22, 24, 30)
PANEL = (34, 37, 46)
PANEL_EDGE = (52, 56, 70)
FG = (225, 228, 236)
DIM = (130, 136, 150)
OK = (80, 200, 120)
WARN = (235, 180, 60)
BAD = (230, 85, 85)
ACCENT = (90, 150, 240)
OFF = (60, 64, 78)
FACE = {"A": (80, 200, 120), "B": (230, 85, 85), "X": (90, 150, 240), "Y": (235, 200, 60)}


class Button:
    def __init__(self, rect, label_fn, on_click, active_fn=lambda: False, color=ACCENT):
        self.rect = pygame.Rect(rect)
        self.label_fn = label_fn
        self.on_click = on_click
        self.active_fn = active_fn
        self.color = color

    def draw(self, surf, font, hover):
        active = self.active_fn()
        fill = self.color if active else OFF
        if hover:
            fill = tuple(min(255, c + 25) for c in fill)
        pygame.draw.rect(surf, fill, self.rect, border_radius=6)
        label = self.label_fn() if callable(self.label_fn) else self.label_fn
        t = font.render(label, True, FG)
        surf.blit(t, t.get_rect(center=self.rect.center))


def text(surf, font, s, pos, color=FG, anchor="topleft"):
    t = font.render(s, True, color)
    r = t.get_rect(**{anchor: pos})
    surf.blit(t, r)
    return r


def panel(surf, rect, title, font):
    pygame.draw.rect(surf, PANEL, rect, border_radius=8)
    pygame.draw.rect(surf, PANEL_EDGE, rect, 1, border_radius=8)
    text(surf, font, title, (rect[0] + 12, rect[1] + 8), DIM)


def chip(surf, font, x, y, label, value, color):
    s = f"{label}: {value}"
    t = font.render(s, True, BG)
    r = pygame.Rect(0, 0, t.get_width() + 16, 22)
    r.topright = (x, y)
    pygame.draw.rect(surf, color, r, border_radius=11)
    surf.blit(t, t.get_rect(center=r.center))
    return r.left - 8


# --------------------------------------------------------------------------
# App
# --------------------------------------------------------------------------


class App:
    def __init__(self):
        self.settings = {"input_slot": "auto", "rumble": True, "autostart": True}
        self._load_settings()

        self.log_lines = []
        self.xi = XInput()
        self.vpad = VirtualPad()

        self.connected = [False] * 4
        self.out_slot = None
        self.baseline = set()       # slots connected before our pad existed
        self.detect_until = 0.0     # while > now, watch for our pad's slot
        self.in_slot = None
        self.state = None
        self.last_packet = None
        self.sent_neutral = True
        self.last_rumble = (0, 0)
        self.vigem_status = "not started"

        self.sends = 0
        self.rate = 0
        self.rate_t = time.perf_counter()
        self.next_scan = 0.0
        self.next_env = 0.0
        self.env = {"hook": False, "steam": launched_by_steam(), "admin": is_admin()}

        self.log(f"Started. XInput: {self.xi.name}. Admin: {self.env['admin']}. "
                 f"Launched via Steam: {self.env['steam']}.")
        if VG_IMPORT_ERROR:
            self.log(f"vgamepad import failed: {VG_IMPORT_ERROR}")

    # ----- settings / log -----
    def _load_settings(self):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                self.settings.update(json.load(f))
        except Exception:
            pass

    def save_settings(self):
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2)
        except Exception as exc:
            self.log(f"Couldn't save settings: {exc}")

    def log(self, msg):
        stamp = time.strftime("%H:%M:%S")
        self.log_lines.append(f"[{stamp}] {msg}")
        self.log_lines = self.log_lines[-200:]
        print(f"[{stamp}] {msg}", flush=True)

    # ----- bridge control -----
    def start_bridge(self):
        if self.vpad.running:
            return
        self.scan_slots()
        self.baseline = {i for i in range(4) if self.connected[i]}
        try:
            self.vpad.start()
        except Exception as exc:
            self.vigem_status = "error"
            self.log(f"Couldn't create virtual controller: {exc}")
            self.log("Is ViGEmBus installed? (pip install vgamepad offers it, or get it from its GitHub releases)")
            return
        self.vigem_status = "ready"
        self.out_slot = None
        self.detect_until = time.perf_counter() + 3.0
        self.sent_neutral = True
        self.last_packet = None
        self.log("Bridge ON - virtual Xbox 360 controller created.")

    def stop_bridge(self):
        if not self.vpad.running:
            return
        self.release_rumble()
        self.vpad.stop()
        self.out_slot = None
        self.detect_until = 0.0
        self.log("Bridge OFF - virtual controller removed.")

    def toggle_bridge(self):
        if self.vpad.running:
            self.stop_bridge()
        else:
            self.start_bridge()

    def release_rumble(self):
        if self.in_slot is not None and self.last_rumble != (0, 0):
            self.xi.set_rumble(self.in_slot, 0, 0)
        self.last_rumble = (0, 0)

    # ----- slots -----
    def scan_slots(self):
        prev = list(self.connected)
        self.connected = [self.xi.get(i) is not None for i in range(4)]
        for i in range(4):
            if self.connected[i] != prev[i]:
                self.log(f"Slot {i + 1} {'connected' if self.connected[i] else 'disconnected'}.")
        now = time.perf_counter()
        if self.vpad.running and self.out_slot is None:
            new = [i for i in range(4) if self.connected[i] and i not in self.baseline]
            if new and now < self.detect_until:
                self.out_slot = new[0]
                self.log(f"Virtual controller is visible as slot {self.out_slot + 1} (excluded from input).")
                self.detect_until = 0.0
            elif self.detect_until and now >= self.detect_until:
                self.detect_until = 0.0
                self.log("Virtual controller isn't visible inside this program "
                         "(normal if Steam hides it). Pick the input slot manually if Auto looks wrong.")

    def resolve_input_slot(self):
        choice = self.settings["input_slot"]
        if choice != "auto":
            return int(choice)
        cands = [i for i in range(4) if self.connected[i] and i != self.out_slot]
        if self.in_slot in cands:
            return self.in_slot
        if not cands:
            return None
        # Prefer controllers that existed before our virtual pad did.
        cands.sort(key=lambda i: (i not in self.baseline, i))
        return cands[0]

    # ----- per-tick work -----
    def tick(self):
        now = time.perf_counter()

        if now >= self.next_env:
            self.env["hook"] = steam_hooked()
            self.next_env = now + 2.0

        if now >= self.next_scan:
            self.scan_slots()
            self.next_scan = now + (0.2 if self.detect_until else 1.0)

        new_in = self.resolve_input_slot()
        if new_in != self.in_slot:
            self.release_rumble()
            self.in_slot = new_in
            self.last_packet = None
            self.log(f"Input slot: {'none' if new_in is None else new_in + 1}.")

        self.state = self.xi.get(self.in_slot) if self.in_slot is not None else None
        looping = self.in_slot is not None and self.in_slot == self.out_slot

        if self.vpad.running:
            if self.state is not None and not looping:
                if self.state.dwPacketNumber != self.last_packet:
                    self.vpad.send(self.state.Gamepad)
                    self.last_packet = self.state.dwPacketNumber
                    self.sends += 1
                    self.sent_neutral = False
            elif not self.sent_neutral:
                self.vpad.neutral()
                self.sent_neutral = True
                self.last_packet = None

            rum = self.vpad.rumble if self.settings["rumble"] else (0, 0)
            if rum != self.last_rumble and self.in_slot is not None and not looping:
                self.xi.set_rumble(self.in_slot, rum[0] * 257, rum[1] * 257)
                self.last_rumble = rum

        if now - self.rate_t >= 1.0:
            self.rate = int(self.sends / (now - self.rate_t))
            self.sends = 0
            self.rate_t = now

    # ----- drawing -----
    def draw(self, surf, fonts, buttons, mouse):
        f, fb, fs = fonts["n"], fonts["b"], fonts["s"]
        surf.fill(BG)

        text(surf, fonts["t"], "FFXI Controller Bridge", (16, 12))
        x = W - 16
        hook = self.env["hook"]
        x = chip(surf, fs, x, 14, "Bridge", "ON" if self.vpad.running else "OFF",
                 OK if self.vpad.running else OFF if not self.vpad.running else BAD)
        x = chip(surf, fs, x, 14, "ViGEmBus", self.vigem_status,
                 OK if self.vigem_status == "ready" else BAD if self.vigem_status == "error" else DIM)
        x = chip(surf, fs, x, 14, "Admin", "yes" if self.env["admin"] else "no", OK if self.env["admin"] else DIM)
        x = chip(surf, fs, x, 14, "Steam launch", "yes" if self.env["steam"] else "no", OK if self.env["steam"] else WARN)
        chip(surf, fs, x, 14, "Steam hook", "yes" if hook else "no", OK if hook else WARN)

        # --- Slots panel ---
        r = (16, 60, 250, 310)
        panel(surf, r, "CONTROLLER SLOTS", fs)
        for i in range(4):
            y = r[1] + 36 + i * 34
            conn = self.connected[i]
            pygame.draw.circle(surf, OK if conn else OFF, (r[0] + 22, y + 9), 6)
            text(surf, f, f"Slot {i + 1}", (r[0] + 36, y), FG if conn else DIM)
            tag, col = ("", DIM)
            if i == self.out_slot:
                tag, col = ("VIRTUAL OUT", WARN)
            elif i == self.in_slot:
                tag, col = ("INPUT", OK)
            elif conn:
                tag, col = ("connected", DIM)
            text(surf, fs, tag, (r[0] + r[2] - 14, y + 2), col, anchor="topright")
        text(surf, fs, "Input source", (r[0] + 12, r[1] + 186), DIM)
        text(surf, fs, "Auto skips the virtual pad.", (r[0] + 12, r[1] + 250), DIM)
        text(surf, fs, "Pick a slot if Auto is wrong.", (r[0] + 12, r[1] + 268), DIM)

        # --- Controller panel ---
        self.draw_controller(surf, fonts, (282, 60, 380, 310))

        # --- Bridge panel ---
        r = (678, 60, 166, 310)
        panel(surf, r, "BRIDGE", fs)
        out = "hidden" if (self.vpad.running and self.out_slot is None and not self.detect_until) else \
              "detecting..." if self.detect_until else \
              (f"slot {self.out_slot + 1}" if self.out_slot is not None else "-")
        text(surf, fs, "Virtual pad", (r[0] + 12, r[1] + 100), DIM)
        text(surf, f, out if self.vpad.running else "off", (r[0] + 12, r[1] + 118))
        text(surf, fs, "Updates / sec", (r[0] + 12, r[1] + 146), DIM)
        text(surf, f, str(self.rate) if self.vpad.running else "-", (r[0] + 12, r[1] + 164))
        rum = self.vpad.rumble
        text(surf, fs, "Rumble from game", (r[0] + 12, r[1] + 192), DIM)
        text(surf, f, f"{rum[0]} / {rum[1]}" if self.vpad.running else "-", (r[0] + 12, r[1] + 210))

        if self.in_slot is not None and self.in_slot == self.out_slot:
            text(surf, fs, "Input = virtual pad! Not", (r[0] + 12, r[1] + 236), BAD)
            text(surf, fs, "forwarding (loop).", (r[0] + 12, r[1] + 252), BAD)

        # --- Log panel ---
        r = (16, 384, 828, 120)
        panel(surf, r, "LOG", fs)
        lines = self.log_lines[-5:]
        for i, line in enumerate(lines):
            text(surf, fs, line[:130], (r[0] + 12, r[1] + 28 + i * 17), FG if i == len(lines) - 1 else DIM)

        for b in buttons:
            b.draw(surf, fb, b.rect.collidepoint(mouse))

    def draw_controller(self, surf, fonts, r):
        f, fs = fonts["n"], fonts["s"]
        live = self.state is not None
        title = "INPUT  (forwarding)" if (live and self.vpad.running and self.in_slot != self.out_slot) \
            else "INPUT  (not forwarding - bridge off)" if live else "INPUT  (no controller on this slot)"
        panel(surf, r, title, fs)
        px, py = r[0], r[1]
        gp = self.state.Gamepad if live else XINPUT_GAMEPAD()
        b = gp.wButtons

        def on(name):
            return bool(b & BTN[name])

        # Triggers
        for label, val, rect, rtl in (("LT", gp.bLeftTrigger, (px + 20, py + 36, 120, 12), False),
                                      ("RT", gp.bRightTrigger, (px + 240, py + 36, 120, 12), True)):
            rr = pygame.Rect(rect)
            pygame.draw.rect(surf, OFF, rr, border_radius=4)
            w = int(rr.w * val / 255)
            if w:
                fr = pygame.Rect(rr.right - w if rtl else rr.x, rr.y, w, rr.h)
                pygame.draw.rect(surf, ACCENT, fr, border_radius=4)
            text(surf, fs, f"{label} {val}", (rr.centerx, rr.bottom + 2), DIM, anchor="midtop")

        # Bumpers
        for label, rect in (("LB", (px + 20, py + 72, 120, 22)), ("RB", (px + 240, py + 72, 120, 22))):
            rr = pygame.Rect(rect)
            pygame.draw.rect(surf, ACCENT if on(label) else OFF, rr, border_radius=11)
            text(surf, fs, label, rr.center, FG, anchor="center")

        # Back / Start
        for label, key, rect in (("Back", "BACK", (px + 144, py + 110, 44, 20)),
                                 ("Start", "START", (px + 194, py + 110, 44, 20))):
            rr = pygame.Rect(rect)
            pygame.draw.rect(surf, ACCENT if on(key) else OFF, rr, border_radius=10)
            text(surf, fs, label, rr.center, FG, anchor="center")

        # Sticks
        for cx, cy, sx, sy, key, label in ((px + 80, py + 160, gp.sThumbLX, gp.sThumbLY, "LS", "L"),
                                           (px + 250, py + 240, gp.sThumbRX, gp.sThumbRY, "RS", "R")):
            rad = 40
            pygame.draw.circle(surf, OFF, (cx, cy), rad)
            pygame.draw.circle(surf, ACCENT if on(key) else PANEL_EDGE, (cx, cy), rad, 3)
            dx = cx + int(sx / 32768 * (rad - 8))
            dy = cy - int(sy / 32768 * (rad - 8))
            pygame.draw.line(surf, PANEL_EDGE, (cx, cy), (dx, dy), 2)
            pygame.draw.circle(surf, FG if live else DIM, (dx, dy), 8)
            text(surf, fs, f"{label} {sx:6d},{sy:6d}", (cx, cy + rad + 4), DIM, anchor="midtop")

        # D-pad
        cx, cy = px + 130, py + 240
        for key, (ox, oy) in (("DUP", (0, -20)), ("DDOWN", (0, 20)), ("DLEFT", (-20, 0)), ("DRIGHT", (20, 0))):
            rr = pygame.Rect(0, 0, 18, 18)
            rr.center = (cx + ox, cy + oy)
            pygame.draw.rect(surf, ACCENT if on(key) else OFF, rr, border_radius=3)

        # Face buttons
        cx, cy = px + 300, py + 160
        for key, (ox, oy) in (("Y", (0, -28)), ("A", (0, 28)), ("X", (-28, 0)), ("B", (28, 0))):
            c = (cx + ox, cy + oy)
            pygame.draw.circle(surf, FACE[key] if on(key) else OFF, c, 14)
            text(surf, fs, key, c, FG, anchor="center")

        if not live:
            text(surf, f, "No input", (px + r[2] // 2, py + 300), DIM, anchor="midbottom")


def main():
    try:
        ctypes.windll.winmm.timeBeginPeriod(1)  # 1 ms timer resolution for smooth polling
    except Exception:
        pass

    pygame.display.init()
    pygame.font.init()
    # SCALED uses SDL's Direct3D renderer, which gives Steam a graphics API to hook.
    screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.RESIZABLE)
    pygame.display.set_caption(f"FFXI Controller Bridge v{APP_VERSION}")

    fonts = {
        "t": pygame.font.SysFont("Segoe UI", 22, bold=True),
        "n": pygame.font.SysFont("Segoe UI", 16),
        "b": pygame.font.SysFont("Segoe UI", 15, bold=True),
        "s": pygame.font.SysFont("Segoe UI", 13),
    }

    app = App()

    def set_slot(v):
        def _f():
            app.settings["input_slot"] = v
            app.save_settings()
            app.log(f"Input source set to {'Auto' if v == 'auto' else 'slot ' + str(v + 1)}.")
        return _f

    def toggle(key, label):
        def _f():
            app.settings[key] = not app.settings[key]
            app.save_settings()
            if key == "rumble" and not app.settings[key]:
                app.release_rumble()
            app.log(f"{label}: {'on' if app.settings[key] else 'off'}.")
        return _f

    buttons = [
        Button((694, 96, 134, 44), lambda: "STOP BRIDGE" if app.vpad.running else "START BRIDGE",
               app.toggle_bridge, lambda: app.vpad.running, color=OK),
        Button((694, 318, 134, 22), lambda: f"Rumble: {'on' if app.settings['rumble'] else 'off'}",
               toggle("rumble", "Rumble passthrough"), lambda: app.settings["rumble"]),
        Button((694, 344, 134, 22), lambda: f"Autostart: {'on' if app.settings['autostart'] else 'off'}",
               toggle("autostart", "Start bridge on launch from Steam"), lambda: app.settings["autostart"]),
    ]
    choices = ["auto", 0, 1, 2, 3]
    for i, v in enumerate(choices):
        x = 28 + (0 if i == 0 else 56 + (i - 1) * 44)
        w = 50 if i == 0 else 38
        buttons.append(Button((x, 268, w, 28), "Auto" if v == "auto" else str(v + 1), set_slot(v),
                              (lambda v=v: app.settings["input_slot"] == v)))

    # Only create the virtual controller automatically when launched from Steam.
    # Opened at the PC, the bridge just shows input, so it never adds a second
    # controller beside the real one that a game could latch onto.
    if app.settings["autostart"]:
        if app.env["steam"]:
            app.start_bridge()
        else:
            app.log("Not launched from Steam: virtual controller not started automatically. "
                    "Press START BRIDGE to start it.")

    clock = pygame.time.Clock()
    next_draw = 0.0
    running = True
    try:
        while running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                    for b in buttons:
                        if b.rect.collidepoint(ev.pos):
                            b.on_click()
                            break

            app.tick()

            now = time.perf_counter()
            if now >= next_draw:
                app.draw(screen, fonts, buttons, pygame.mouse.get_pos())
                pygame.display.flip()
                next_draw = now + 1 / 60

            clock.tick(250)  # ~250 Hz polling
    finally:
        app.stop_bridge()
        pygame.quit()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(ERROR_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + traceback.format_exc() + "\n")
        raise
