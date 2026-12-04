"""
QUANTIX ULTIMATE - Stage 10.2 NEXUS
pc_control.py - control the real Windows PC with your hand (PC LINK mode).

    POINT                      move the real mouse cursor (index fingertip)
    PINCH thumb + index        left click; pinch twice quickly = double click;
                               keep pinching and move = drag
    PINCH thumb + middle       right click (index, ring and pinky stay open)
    V-SIGN, hold up / down     smooth scrolling (further from the start = faster)
    3 FINGERS + flick up       Task View (all windows)      flick down = show desktop
    THUMB + PINKY ("call me")  move up / down = volume up / down
    FAST OPEN-HAND SWIPE       Alt+Tab to the next / previous window
    FIST 1.5 s                 leave PC LINK      (also: F8 anywhere, or "QUANTIX MOUSE OFF")

The cursor is moved by its own 125 Hz thread that glides towards the hand, so it
looks smooth even when the camera gives only 20-30 frames per second.
Only Windows APIs that ship with Windows are used (ctypes, user32), nothing to install.
On other systems (and in the self test) a dry-run backend records the actions instead.
Safety: touching the real mouse pauses hand control for a moment, the mouse button is
always released when the hand is lost or PC LINK ends, and F8 works even when the
QUANTIX window is not focused.
"""

import math
import os
import subprocess
import sys
import threading
import time
from collections import deque

import config
from gestures import FIST, PINCH, VSIGN

VK_F8 = 0x77
VK_MENU, VK_SHIFT, VK_TAB, VK_CONTROL = 0x12, 0x10, 0x09, 0x11
VK_RETURN, VK_ESCAPE, VK_F4, VK_UP, VK_DOWN = 0x0D, 0x1B, 0x73, 0x26, 0x28
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF
VK_MEDIA_NEXT, VK_MEDIA_PREV, VK_MEDIA_PLAY_PAUSE = 0xB0, 0xB1, 0xB3
VK_LWIN, VK_D = 0x5B, 0x44
VK_C, VK_V, VK_Z, VK_T, VK_W = 0x43, 0x56, 0x5A, 0x54, 0x57
VK_PLUS, VK_MINUS = 0xBB, 0xBD
VK_A, VK_X, VK_Y, VK_S, VK_L, VK_H, VK_F = 0x41, 0x58, 0x59, 0x53, 0x4C, 0x48, 0x46
VK_SPACE, VK_BACK, VK_DELETE, VK_F5, VK_LEFT, VK_RIGHT = 0x20, 0x08, 0x2E, 0x74, 0x25, 0x27
VK_PRIOR, VK_NEXT, VK_HOME, VK_END = 0x21, 0x22, 0x24, 0x23

MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_KEYUP = 0x0002

APPS = {                       # voice "QUANTIX OPEN CHROME" etc.
    "chrome": "chrome", "browser": "msedge", "edge": "msedge", "notepad": "notepad",
    "explorer": "explorer", "files": "explorer", "calculator": "calc", "paint": "mspaint",
    "settings": "ms-settings:", "obs": "obs64", "youtube": "https://www.youtube.com",
    "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "github": "https://github.com", "whatsapp": "whatsapp:", "spotify": "spotify:",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "vs code": "code",
    "terminal": "wt", "command prompt": "cmd", "camera": "microsoft.windows.camera:",
    "store": "ms-windows-store:", "photos": "ms-photos:", "task manager": "taskmgr",
}

# Stage 13: every PC action voice can trigger. Command id -> (key combo, what to show)
SHORTCUTS = {
    "copy": ((VK_CONTROL, VK_C), "COPY"), "paste": ((VK_CONTROL, VK_V), "PASTE"),
    "cut": ((VK_CONTROL, VK_X), "CUT"), "undo": ((VK_CONTROL, VK_Z), "UNDO"),
    "redo": ((VK_CONTROL, VK_Y), "REDO"), "select_all": ((VK_CONTROL, VK_A), "SELECT ALL"),
    "save": ((VK_CONTROL, VK_S), "SAVE"), "find": ((VK_CONTROL, VK_F), "FIND"),
    "new_tab": ((VK_CONTROL, VK_T), "NEW TAB"), "close_tab": ((VK_CONTROL, VK_W), "CLOSE TAB"),
    "next_tab": ((VK_CONTROL, VK_TAB), "NEXT TAB"), "previous_tab": ((VK_CONTROL, VK_SHIFT, VK_TAB), "PREVIOUS TAB"),
    "reopen_tab": ((VK_CONTROL, VK_SHIFT, VK_T), "REOPEN TAB"), "address_bar": ((VK_CONTROL, VK_L), "ADDRESS BAR"),
    "history": ((VK_CONTROL, VK_H), "HISTORY"), "refresh": ((VK_F5,), "REFRESH"),
    "go_back": ((VK_MENU, VK_LEFT), "BACK"), "go_forward": ((VK_MENU, VK_RIGHT), "FORWARD"),
    "zoom_in": ((VK_CONTROL, VK_PLUS), "ZOOM IN"), "zoom_out": ((VK_CONTROL, VK_MINUS), "ZOOM OUT"),
    "enter": ((VK_RETURN,), "ENTER"), "escape": ((VK_ESCAPE,), "ESCAPE"), "space": ((VK_SPACE,), "SPACE"),
    "tab": ((VK_TAB,), "TAB"), "backspace": ((VK_BACK,), "BACKSPACE"), "delete": ((VK_DELETE,), "DELETE"),
    "page_up": ((VK_PRIOR,), "PAGE UP"), "page_down": ((VK_NEXT,), "PAGE DOWN"),
    "top": ((VK_CONTROL, VK_HOME), "TOP"), "bottom": ((VK_CONTROL, VK_END), "BOTTOM"),
    "task_view": ((VK_LWIN, VK_TAB), "TASK VIEW"), "start_menu": ((VK_LWIN,), "START"),
    "maximize": ((VK_LWIN, VK_UP), "MAXIMIZE"), "minimize": ((VK_LWIN, VK_DOWN), "MINIMIZE"),
    "close_window": ((VK_MENU, VK_F4), "CLOSE WINDOW"), "snip": ((VK_LWIN, VK_SHIFT, VK_S), "SNIP"),
    "lock": ((VK_LWIN, VK_L), "LOCK"), "dictate": ((VK_LWIN, VK_H), "VOICE TYPING"),
    "show_desktop": ((VK_LWIN, VK_D), "SHOW DESKTOP"),
}
MOUSE_STEP = {"mouse_up": (0, -1), "mouse_down": (0, 1), "mouse_left": (-1, 0), "mouse_right": (1, 0)}


# ---------------------------------------------------------------------- backends
class WinBackend:
    """Real input through user32 (Windows only)."""

    available = True

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        self.user32 = ctypes.windll.user32
        try:                                    # real pixels on scaled (125 %, 150 %) displays
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:                       # noqa: BLE001
            try:
                self.user32.SetProcessDPIAware()
            except Exception:                   # noqa: BLE001
                pass
        self._pt = wintypes.POINT()

    def screen_size(self):
        return self.user32.GetSystemMetrics(0), self.user32.GetSystemMetrics(1)

    def get_cursor(self):
        self.user32.GetCursorPos(self.ct.byref(self._pt))
        return self._pt.x, self._pt.y

    def move(self, x, y):
        self.user32.SetCursorPos(int(x), int(y))

    def mouse(self, flags, data=0):
        self.user32.mouse_event(flags, 0, 0, int(data), 0)

    def key(self, vk, up=False):
        self.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, 0)

    def key_pressed_edge(self, vk):
        """True once each time the key goes down (works without window focus)."""
        return bool(self.user32.GetAsyncKeyState(vk) & 0x0001)

    def key_down(self, vk):
        """True while the key is held (works without window focus)."""
        return bool(self.user32.GetAsyncKeyState(vk) & 0x8000)


class DryBackend:
    """Records actions instead of doing them (non-Windows, tests)."""

    available = False

    def __init__(self, screen=(1920, 1080)):
        self.size = screen
        self.cursor = (screen[0] // 2, screen[1] // 2)
        self.log = []
        self.pending_keys = []

    def screen_size(self):
        return self.size

    def get_cursor(self):
        return self.cursor

    def move(self, x, y):
        self.cursor = (int(x), int(y))
        self.log.append(("move", int(x), int(y)))

    def mouse(self, flags, data=0):
        self.log.append(("mouse", flags, int(data)))

    def key(self, vk, up=False):
        self.log.append(("key", vk, up))

    def key_down(self, vk):
        return vk in getattr(self, "held", set())

    def key_pressed_edge(self, vk):
        if vk in self.pending_keys:
            self.pending_keys.remove(vk)
            return True
        return False


def make_backend(force_dry=False):
    if not force_dry and sys.platform.startswith("win"):
        try:
            return WinBackend()
        except Exception as exc:                # noqa: BLE001
            print(f"[pc] Windows input not available: {exc!r}")
    return DryBackend()


# ---------------------------------------------------------------------- helpers
def _run_hidden(cmd):
    """Run a PowerShell one-liner in the background without a console window."""
    def work():
        try:
            flags = 0x08000000 if sys.platform.startswith("win") else 0   # CREATE_NO_WINDOW
            subprocess.run(["powershell", "-NoProfile", "-Command", cmd], timeout=8,
                           capture_output=True, creationflags=flags)
        except Exception:                       # noqa: BLE001
            pass
    threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------------- smoothing
class Euro1D:
    """One Euro filter for a 2D point: steady when slow, quick when fast."""

    def __init__(self, min_cutoff, beta, d_cutoff=1.2):
        self.mc, self.beta, self.dc = min_cutoff, beta, d_cutoff
        self.x = self.dx = self.t = None

    def reset(self):
        self.x = self.dx = self.t = None

    @staticmethod
    def _a(cut, dt):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cut * dt))

    def __call__(self, x, y, t):
        if self.x is None:
            self.x, self.dx, self.t = (x, y), (0.0, 0.0), t
            return x, y
        dt = max(t - self.t, 1e-3)
        dx = ((x - self.x[0]) / dt, (y - self.x[1]) / dt)
        ad = self._a(self.dc, dt)
        self.dx = (ad * dx[0] + (1 - ad) * self.dx[0], ad * dx[1] + (1 - ad) * self.dx[1])
        speed = math.hypot(*self.dx)
        a = self._a(self.mc + self.beta * speed, dt)
        self.x = (a * x + (1 - a) * self.x[0], a * y + (1 - a) * self.x[1])
        self.t = t
        return self.x


class CursorDriver:
    """Moves the real cursor at ~125 Hz, gliding towards the latest target."""

    def __init__(self, be, threaded):
        self.be = be
        self.threaded = threaded
        self.lock = threading.Lock()
        self.target = None
        self.pos = None
        self.last_set = None
        self.snap = False
        self.running = False
        self.thread = None

    def start(self):
        if self.threaded and not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def stop(self):
        self.running = False
        with self.lock:
            self.target = None

    def set_target(self, x, y, snap=False):
        with self.lock:
            self.target = (float(x), float(y))
            self.snap = self.snap or snap
        if not self.threaded:                      # tests / dry run: move straight away
            self._step(1.0)

    def reset(self, x=None, y=None):
        with self.lock:
            self.target = None
            self.pos = None if x is None else (float(x), float(y))
            self.last_set = None

    def _step(self, dt):
        with self.lock:
            tgt = self.target
            if tgt is None:
                return
            if self.pos is None or self.snap:
                self.pos = tgt
                self.snap = False
            else:
                d = math.hypot(tgt[0] - self.pos[0], tgt[1] - self.pos[1])
                k = config.PC_GLIDE + d / 40.0             # far away = catch up faster
                a = 1.0 - math.exp(-k * dt)
                self.pos = (self.pos[0] + (tgt[0] - self.pos[0]) * a,
                            self.pos[1] + (tgt[1] - self.pos[1]) * a)
            x, y = int(round(self.pos[0])), int(round(self.pos[1]))
            if (x, y) != self.last_set:
                self.be.move(x, y)
                self.last_set = (x, y)

    def _loop(self):
        last = time.perf_counter()
        while self.running:
            time.sleep(0.008)
            now = time.perf_counter()
            try:
                self._step(min(now - last, 0.05))
            except Exception:                          # noqa: BLE001
                pass
            last = now


# ---------------------------------------------------------------------- PC LINK
def _d(pts, a, b):
    return math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1])


class PCLink:
    def __init__(self, backend=None, threaded=None):
        self.be = backend or make_backend()
        threaded = self.be.available if threaded is None else threaded
        self.cursor = CursorDriver(self.be, threaded)
        self.filter = Euro1D(config.PC_FILTER_MIN_CUTOFF, config.PC_FILTER_BETA)
        self.active = False
        self.t_on = 0.0
        self.sw, self.sh = self.be.screen_size()
        self.down = False
        self.paused_until = 0.0
        self.hist = deque(maxlen=16)        # (t, x, y) raw screen target, for click stabilising
        self.click_lock = None              # (x, y, t) cursor held still right after a pinch
        self.scroll_ref = None
        self.scroll_acc = 0.0
        self.fist_since = None
        self.last_swipe = -10.0
        self.rc_frames = 0
        self.rc_last = -10.0
        self.three_hist = deque()
        self.three_last = -10.0
        self.vol_ref = None
        self.brightness = 70
        self.status = "OFF"
        self.mode = "OFF"
        self.box = config.PC_ACTIVE_BOX     # part of the camera image mapped to the screen
        self.stats = {"clicks": 0, "right_clicks": 0, "scrolls": 0, "switches": 0,
                      "volume": 0, "task_view": 0, "desktop": 0}

    @property
    def real(self):
        return self.be.available

    @property
    def pos(self):
        return self.cursor.pos

    # -------------------------------------------------------------- on / off
    def start(self, now):
        self.active = True
        self.t_on = now
        self.filter.reset()
        try:
            cx, cy = self.be.get_cursor()
        except Exception:                       # noqa: BLE001
            cx, cy = self.sw // 2, self.sh // 2
        self.cursor.reset(cx, cy)
        self.cursor.start()
        self.fist_since = None
        self.status = self.mode = "ACTIVE"

    def stop(self):
        self._release()
        self.cursor.stop()
        self.active = False
        self.status = self.mode = "OFF"
        self.scroll_ref = None
        self.vol_ref = None

    def _release(self):
        if self.down:
            self.be.mouse(MOUSEEVENTF_LEFTUP)
            self.down = False
        self.click_lock = None

    def talk_key_down(self):
        """Stage 13.1: push-to-talk. Returns the name of the talk key held, or None."""
        keys = getattr(config, "VOICE_PTT_KEYS", {config.VOICE_PTT_KEY: "TALK KEY"})
        try:
            for vk, name in keys.items():
                if self.be.key_down(vk):
                    return name
        except Exception:                       # noqa: BLE001
            pass
        return None

    def hotkey_pressed(self):
        """F8 anywhere toggles PC LINK."""
        try:
            return self.be.key_pressed_edge(VK_F8)
        except Exception:                       # noqa: BLE001
            return False

    # -------------------------------------------------------------- mapping
    def map_point(self, x, y, fw, fh):
        bx0, by0, bx1, by1 = self.box
        u = (x / fw - bx0) / (bx1 - bx0)
        v = (y / fh - by0) / (by1 - by0)
        u, v = min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0)
        return u * (self.sw - 1), v * (self.sh - 1)

    def box_px(self, fw, fh):
        bx0, by0, bx1, by1 = self.box
        return int(bx0 * fw), int(by0 * fh), int(bx1 * fw), int(by1 * fh)

    # -------------------------------------------------------------- hand shapes
    @staticmethod
    def _three(gf):
        f = gf.fingers or {}
        return (f.get("index") == "ext" and f.get("middle") == "ext" and f.get("ring") == "ext"
                and f.get("pinky") == "curl")

    @staticmethod
    def _shaka(gf):
        f = gf.fingers or {}
        return (gf.thumb_ext and f.get("pinky") == "ext" and f.get("index") == "curl"
                and f.get("middle") == "curl" and f.get("ring") == "curl")

    @staticmethod
    def _middle_pinch(gf):
        pts, palm = gf.pts, max(gf.palm, 1.0)
        mid, idx = _d(pts, 4, 12) / palm, _d(pts, 4, 8) / palm
        f = gf.fingers or {}
        # ring / pinky must be open too, so a normal pointing hand (thumb resting on the
        # curled middle finger) never right-clicks by accident
        return (gf.pose != PINCH and f.get("index") == "ext"
                and (f.get("ring") == "ext" or f.get("pinky") == "ext")
                and mid < config.PC_RIGHT_PINCH and mid < 0.6 * idx)

    # -------------------------------------------------------------- per frame
    def update(self, gf, now, fw, fh):
        """Returns event names: click, release, right_click, scroll, switch, task_view,
        desktop, volume, exit, paused."""
        ev = []
        if not self.active:
            return ev
        hand = gf is not None and gf.hand_present and gf.pts is not None and gf.tracking != "SEARCHING"
        if not hand:
            if self.down:
                self._release()
                ev.append("release")
            self.scroll_ref = self.vol_ref = None
            self.fist_since = None
            self.three_hist.clear()
            self.status = "NO HAND"
            return ev

        # touching the real mouse wins: pause hand control
        last = self.cursor.last_set
        if last is not None:
            cx, cy = self.be.get_cursor()
            if math.hypot(cx - last[0], cy - last[1]) > config.PC_MOUSE_OVERRIDE_PX:
                self._release()
                self.paused_until = now + config.PC_PAUSE_SECONDS
                self.cursor.reset(cx, cy)
                self.filter.reset()
                ev.append("paused")
        if now < self.paused_until:
            self.status = "PAUSED (MOUSE)"
            return ev

        pose = gf.pose
        # leave with a held fist
        if pose == FIST:
            self.fist_since = self.fist_since or now
            if now - self.fist_since >= config.PC_EXIT_FIST:
                self.stop()
                ev.append("exit")
                return ev
            self.status = f"FIST - EXIT IN {max(0.0, config.PC_EXIT_FIST - (now - self.fist_since)):.1f} s"
            return ev
        self.fist_since = None

        # scroll: V-sign works like a joystick - hold above / below where it started
        if pose == VSIGN:
            self._release()
            cy = gf.center[1]
            if self.scroll_ref is None:
                self.scroll_ref, self.scroll_t = cy, now
            else:
                dt = min(max(now - self.scroll_t, 1e-3), 0.1)
                self.scroll_t = now
                off = (self.scroll_ref - cy) / max(gf.palm, 1.0)          # palm sizes, up = +
                dead = config.PC_SCROLL_DEADZONE
                if abs(off) > dead:
                    speed = math.copysign((abs(off) - dead) ** 1.3, off) * config.PC_SCROLL_SPEED
                    self.scroll_acc += speed * dt
                    units = int(self.scroll_acc)                          # 120 units = 1 notch
                    if units:
                        self.be.mouse(MOUSEEVENTF_WHEEL, units)
                        self.scroll_acc -= units
                        self.stats["scrolls"] += 1
                        ev.append("scroll")
            self.status = "SCROLL"
            return ev
        self.scroll_ref = None
        self.scroll_acc = 0.0

        # volume: thumb + pinky out, move up / down
        if self._shaka(gf):
            self._release()
            cy = gf.center[1]
            if self.vol_ref is None:
                self.vol_ref = cy
            step = config.PC_VOLUME_STEP * max(gf.palm, 1.0)
            while cy < self.vol_ref - step:
                self.tap(VK_VOLUME_UP)
                self.vol_ref -= step
                self.stats["volume"] += 1
                ev.append("volume")
            while cy > self.vol_ref + step:
                self.tap(VK_VOLUME_DOWN)
                self.vol_ref += step
                self.stats["volume"] -= 1
                ev.append("volume")
            self.status = "VOLUME"
            return ev
        self.vol_ref = None

        # three fingers: flick up = Task View, flick down = desktop
        if self._three(gf):
            self._release()
            self.three_hist.append((now, gf.center[1], max(gf.palm, 1.0)))
            while self.three_hist and now - self.three_hist[0][0] > 0.45:
                self.three_hist.popleft()
            t0, y0, palm = self.three_hist[0]
            dy = (gf.center[1] - y0) / palm
            if now - self.three_last > 1.2 and abs(dy) >= config.PC_FLICK_DIST:
                self.three_last = now
                self.three_hist.clear()
                if dy < 0:
                    self.tap(VK_LWIN, VK_TAB)
                    self.stats["task_view"] += 1
                    ev.append("task_view")
                else:
                    self.show_desktop()
                    self.stats["desktop"] += 1
                    ev.append("desktop")
            self.status = "3 FINGERS: FLICK UP / DOWN"
            return ev
        self.three_hist.clear()

        # right click: thumb touches the middle finger
        if self._middle_pinch(gf) and not self.down:
            self.rc_frames += 1
            if self.rc_frames == 3 and now - self.rc_last > 0.6:
                self.right_click()
                self.rc_last = now
                self.stats["right_clicks"] += 1
                ev.append("right_click")
            self.status = "RIGHT CLICK"
            return ev
        self.rc_frames = 0

        # switch windows with a fast open-hand swipe
        for name, data in gf.events:
            if name == "swipe" and now - self.last_swipe > 1.0 and not self.down:
                self.last_swipe = now
                self.alt_tab(back=data["direction"] < 0)
                ev.append("switch")

        # cursor
        tip = gf.pts[8]
        rx, ry = self.map_point(tip[0], tip[1], fw, fh)
        self.hist.append((now, rx, ry))
        tx, ty = self.filter(rx, ry, now)
        pinch = pose == PINCH

        if pinch and not self.down:
            # click where the finger was just BEFORE the pinch (pinching moves the fingertip)
            old = [h for h in self.hist if now - h[0] >= config.PC_CLICK_LOOKBACK]
            lx, ly = (old[-1][1], old[-1][2]) if old else (tx, ty)
            if self.cursor.pos is not None and math.hypot(lx - self.cursor.pos[0], ly - self.cursor.pos[1]) < 80:
                lx, ly = self.cursor.pos                 # stay exactly where the cursor already is
            self.cursor.set_target(lx, ly, snap=True)
            self.be.mouse(MOUSEEVENTF_LEFTDOWN)
            self.down = True
            self.click_lock = (lx, ly, now, rx, ry)
            self.stats["clicks"] += 1
            ev.append("click")
        elif not pinch and self.down:
            self._release()
            ev.append("release")

        if self.down and self.click_lock is not None:
            lx, ly, t_lock, px, py = self.click_lock
            # hold still right after the pinch so clicks / double clicks land on target;
            # moving clearly away turns it into a drag
            if math.hypot(rx - px, ry - py) > config.PC_DRAG_START_PX or now - t_lock > 0.6:
                self.click_lock = None
                self.filter.reset()
                self.filter(lx, ly, now)
            else:
                self.status = "CLICK"
                return ev
        if self.down:
            self.cursor.set_target(tx, ty)
            self.status = "DRAG"
        else:
            self.cursor.set_target(tx, ty)
            self.status = "POINT"
        return ev

    # -------------------------------------------------------------- one-shot actions
    def tap(self, *vks):
        for vk in vks:
            self.be.key(vk)
        for vk in reversed(vks):
            self.be.key(vk, up=True)

    def alt_tab(self, back=False):
        self.stats["switches"] += 1
        if back:
            self.tap(VK_MENU, VK_SHIFT, VK_TAB)
        else:
            self.tap(VK_MENU, VK_TAB)

    def right_click(self):
        self.be.mouse(MOUSEEVENTF_RIGHTDOWN)
        self.be.mouse(MOUSEEVENTF_RIGHTUP)

    def left_click(self):
        self.be.mouse(MOUSEEVENTF_LEFTDOWN)
        self.be.mouse(MOUSEEVENTF_LEFTUP)

    def double_click(self):
        self.left_click()
        self.left_click()

    def scroll(self, notches):
        self.be.mouse(MOUSEEVENTF_WHEEL, 120 * notches)

    def volume(self, what, steps=5):
        vk = {"up": VK_VOLUME_UP, "down": VK_VOLUME_DOWN, "mute": VK_VOLUME_MUTE}[what]
        for _ in range(1 if what == "mute" else steps):
            self.tap(vk)

    def media(self, what):
        self.tap({"play": VK_MEDIA_PLAY_PAUSE, "next": VK_MEDIA_NEXT, "prev": VK_MEDIA_PREV}[what])

    def show_desktop(self):
        self.tap(VK_LWIN, VK_D)

    def shortcut(self, name):
        """Keyboard shortcuts for voice commands."""
        self.tap(*SHORTCUTS[name][0])
        return SHORTCUTS[name][1]

    def nudge(self, name, big=False):
        """Move the real cursor a step by voice ("mouse up")."""
        dx, dy = MOUSE_STEP[name]
        step = config.VOICE_MOUSE_STEP * (3 if big else 1)
        x, y = self.be.get_cursor()
        nx = min(max(x + dx * step, 0), self.sw - 1)
        ny = min(max(y + dy * step, 0), self.sh - 1)
        self.be.move(nx, ny)
        self.cursor.reset(nx, ny)

    def center_cursor(self):
        self.be.move(self.sw // 2, self.sh // 2)

    def execute(self, cmd):
        """Run a PC command id. Returns the text to show, or None if it is not a PC command."""
        if cmd.startswith("key:"):
            name = cmd[4:]
            return self.shortcut(name) if name in SHORTCUTS else None
        if cmd.startswith("app:"):
            name = cmd[4:]
            return f"OPENING {name.upper()}" if self.open_app(name) else "APP NOT FOUND"
        if cmd.startswith("mouse:"):
            name = cmd[6:]
            if name == "center":
                self.center_cursor()
                return "MOUSE CENTRE"
            big = name.endswith("_far")
            name = name.replace("_far", "")
            if name in MOUSE_STEP:
                self.nudge(name, big)
                return name.replace("_", " ").upper()
            return None
        simple = {
            "pc_click": (self.left_click, "CLICK"), "pc_right_click": (self.right_click, "RIGHT CLICK"),
            "pc_double_click": (self.double_click, "DOUBLE CLICK"),
            "pc_scroll_up": (lambda: self.scroll(5), "SCROLL UP"),
            "pc_scroll_down": (lambda: self.scroll(-5), "SCROLL DOWN"),
            "pc_switch": (self.alt_tab, "NEXT WINDOW"), "pc_desktop": (self.show_desktop, "SHOW DESKTOP"),
            "vol_up": (lambda: self.volume("up"), "VOLUME UP"), "vol_down": (lambda: self.volume("down"), "VOLUME DOWN"),
            "vol_mute": (lambda: self.volume("mute"), "MUTE"), "media_play": (lambda: self.media("play"), "PLAY / PAUSE"),
            "media_next": (lambda: self.media("next"), "NEXT TRACK"), "media_prev": (lambda: self.media("prev"), "PREVIOUS TRACK"),
        }
        if cmd in simple:
            simple[cmd][0]()
            return simple[cmd][1]
        if cmd in ("bright_up", "bright_down"):
            return f"BRIGHTNESS {self.set_brightness(20 if cmd == 'bright_up' else -20)}%"
        return None

    def open_app(self, name):
        target = APPS.get(name)
        if target is None:
            return False
        if self.real:
            try:
                os.startfile(target)                    # noqa: S606  (Windows only)
            except OSError:
                try:
                    subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=0x08000000)
                except Exception:                       # noqa: BLE001
                    return False
        return True

    def set_brightness(self, delta):
        """Laptop screens only (WMI). Runs in the background."""
        self.brightness = int(min(100, max(5, self.brightness + delta)))
        if self.real:
            _run_hidden("(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                        f".WmiSetBrightness(1,{self.brightness})")
        return self.brightness
