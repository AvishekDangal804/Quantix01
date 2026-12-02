"""
QUANTIX ULTIMATE - Stage 10 NEXUS
pc_control.py - control the real Windows PC with your hand (PC LINK mode).

    POINT / any hand  move the real mouse cursor (index fingertip)
    PINCH             left mouse button down, release = button up (click and drag)
    V-SIGN + move     scroll up / down
    FAST SWIPE        Alt+Tab to the next / previous window
    FIST 1.5 s        leave PC LINK            (also: F8 anywhere, or say "mouse off")

Only Windows APIs that ship with Windows are used (ctypes, user32), nothing to install.
On other systems (and in the self test) a dry-run backend records the actions instead.
Safety: touching the real mouse pauses hand control for a moment, the mouse button is
always released when the hand is lost or PC LINK ends, and F8 works even when the
QUANTIX window is not focused.
"""

import math
import subprocess
import sys
import threading
from collections import deque

import config
from gestures import FIST, PINCH, VSIGN

VK_F8 = 0x77
VK_MENU, VK_SHIFT, VK_TAB = 0x12, 0x10, 0x09
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF
VK_MEDIA_NEXT, VK_MEDIA_PREV, VK_MEDIA_PLAY_PAUSE = 0xB0, 0xB1, 0xB3
VK_LWIN, VK_D = 0x5B, 0x44

MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_WHEEL = 0x0800
KEYEVENTF_KEYUP = 0x0002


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


# ---------------------------------------------------------------------- PC LINK
class PCLink:
    def __init__(self, backend=None):
        self.be = backend or make_backend()
        self.active = False
        self.t_on = 0.0
        self.sw, self.sh = self.be.screen_size()
        self.pos = None                     # smoothed screen position
        self.last_set = None
        self.down = False
        self.paused_until = 0.0
        self.hist = deque(maxlen=12)        # (t, x, y) of the raw target, for click stabilising
        self.scroll_ref = None
        self.scroll_acc = 0.0
        self.fist_since = None
        self.last_swipe = -10.0
        self.brightness = 70
        self.status = "OFF"
        self.box = config.PC_ACTIVE_BOX     # part of the camera image mapped to the screen
        self.stats = {"clicks": 0, "scrolls": 0, "switches": 0}

    @property
    def real(self):
        return self.be.available

    # -------------------------------------------------------------- on / off
    def start(self, now):
        self.active = True
        self.t_on = now
        self.pos = None
        self.fist_since = None
        self.status = "ACTIVE"

    def stop(self):
        self._release()
        self.active = False
        self.status = "OFF"
        self.scroll_ref = None

    def _release(self):
        if self.down:
            self.be.mouse(MOUSEEVENTF_LEFTUP)
            self.down = False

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

    # -------------------------------------------------------------- per frame
    def update(self, gf, now, fw, fh):
        """Returns a list of event names: click, release, scroll, switch, exit, paused."""
        ev = []
        if not self.active:
            return ev
        hand = gf is not None and gf.hand_present and gf.pts is not None and gf.tracking != "SEARCHING"
        if not hand:
            if self.down:
                self._release()
                ev.append("release")
            self.scroll_ref = None
            self.fist_since = None
            self.status = "NO HAND"
            return ev

        # touching the real mouse wins: pause hand control
        if self.last_set is not None:
            cx, cy = self.be.get_cursor()
            if math.hypot(cx - self.last_set[0], cy - self.last_set[1]) > config.PC_MOUSE_OVERRIDE_PX:
                self._release()
                self.paused_until = now + config.PC_PAUSE_SECONDS
                self.pos = (float(cx), float(cy))
                self.last_set = None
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
        else:
            self.fist_since = None

        tip = gf.pts[8]
        tx, ty = self.map_point(tip[0], tip[1], fw, fh)
        self.hist.append((now, tx, ty))

        # scroll: V-sign, move the hand up / down
        if pose == VSIGN:
            self._release()
            cy = gf.center[1]
            if self.scroll_ref is None:
                self.scroll_ref = cy
            else:
                d = (self.scroll_ref - cy) / max(gf.palm, 1.0)      # palm sizes, up = positive
                self.scroll_acc += d * config.PC_SCROLL_GAIN
                self.scroll_ref = cy
                notches = int(self.scroll_acc)
                if notches:
                    self.be.mouse(MOUSEEVENTF_WHEEL, 120 * notches)
                    self.scroll_acc -= notches
                    self.stats["scrolls"] += abs(notches)
                    ev.append("scroll")
            self.status = "SCROLL"
            return ev
        self.scroll_ref = None
        self.scroll_acc = 0.0

        # switch windows with a fast open-hand swipe
        for name, data in gf.events:
            if name == "swipe" and now - self.last_swipe > 1.0 and not self.down:
                self.last_swipe = now
                self.alt_tab(back=data["direction"] < 0)
                ev.append("switch")

        # cursor: extra smoothing on top of the One Euro filter, faster for big moves
        if pose == PINCH or self.down:
            # the fingertip moves while pinching: hold the point from just before the pinch
            if not self.down:
                old = [h for h in self.hist if now - h[0] >= config.PC_CLICK_LOOKBACK]
                if old:
                    tx, ty = old[-1][1], old[-1][2]
        if self.pos is None:
            self.pos = (tx, ty)
        else:
            dist = math.hypot(tx - self.pos[0], ty - self.pos[1])
            a = min(1.0, config.PC_SMOOTH_MIN + dist / config.PC_SMOOTH_FAST_PX)
            if self.down:
                a *= 0.8
            self.pos = (self.pos[0] + (tx - self.pos[0]) * a, self.pos[1] + (ty - self.pos[1]) * a)
        x, y = int(round(self.pos[0])), int(round(self.pos[1]))
        if self.last_set is None or (x, y) != self.last_set:
            self.be.move(x, y)
        self.last_set = (x, y)

        # click / drag with pinch
        if pose == PINCH and not self.down:
            self.be.mouse(MOUSEEVENTF_LEFTDOWN)
            self.down = True
            self.stats["clicks"] += 1
            ev.append("click")
        elif pose != PINCH and self.down:
            self._release()
            ev.append("release")
        self.status = "DRAG" if self.down else "POINT"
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

    def volume(self, what, steps=5):
        vk = {"up": VK_VOLUME_UP, "down": VK_VOLUME_DOWN, "mute": VK_VOLUME_MUTE}[what]
        for _ in range(1 if what == "mute" else steps):
            self.tap(vk)

    def media(self, what):
        self.tap({"play": VK_MEDIA_PLAY_PAUSE, "next": VK_MEDIA_NEXT, "prev": VK_MEDIA_PREV}[what])

    def show_desktop(self):
        self.tap(VK_LWIN, VK_D)

    def set_brightness(self, delta):
        """Laptop screens only (WMI). Runs in the background."""
        self.brightness = int(min(100, max(5, self.brightness + delta)))
        if self.real:
            _run_hidden("(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
                        f".WmiSetBrightness(1,{self.brightness})")
        return self.brightness
