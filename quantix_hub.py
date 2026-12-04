"""
QUANTIX HUB - one window to start everything.

    Double-click START_QUANTIX_HUB.bat   (or: .venv\\Scripts\\python.exe quantix_hub.py)

Click a card (or press its number). Each program opens in its own window;
the hub shows which ones are running. Esc / Q closes the hub only.
"""

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
QU = ROOT / "quantix_ultimate"
PROTO = ROOT / "quantix3d_prototype"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
if not PY.exists():
    PY = Path(sys.executable)
sys.path.insert(0, str(QU))
from ui_kit import TextRenderer, glass, rounded_rect  # noqa: E402  (QUANTIX's own UI kit)

W, H = 1180, 750
NEW_CONSOLE = 0x00000010 if sys.platform.startswith("win") else 0

CARDS = [
    ("QUANTIX", "Virtual computer", "webcam, gestures, windows, energy core,\nshield, fire, physics, voice", "app",
     [str(PY), "main.py", "--mode", "art"], QU),
    ("QUANTIX DEMO", "Recording layout", "same app, clean look for\nfilming videos", "app",
     [str(PY), "main.py", "--mode", "demo"], QU),
    ("3D PROTOTYPE", "Panda3D GPU renderer", "real 3D energy sphere, metal and\nglass rings, bloom, snap = Avi", "app",
     [str(PY), "proto_main.py"], PROTO),
    ("3D DEMO", "No webcam", "the 3D sphere with a simulated\nhand - summon, charge, throw", "app",
     [str(PY), "proto_main.py", "--demo"], PROTO),
    ("VOICE CONTROL", "Talk to your laptop", "hold Right Ctrl / Right Alt / F9\nand speak: \"open chrome\"", "console",
     [str(PY), "voice_pc.py"], QU),
    ("SELF TESTS", "Check everything", "56 QUANTIX tests, then the\n3D prototype tests", "console",
     f'cmd /k ""{PY}" self_test.py & cd /d "{PROTO}" & "{PY}" proto_selftest.py"', QU),
    ("PROJECT FOLDER", "All QUANTIX files", "code, backups, captures,\nREADME files", "folder", ROOT, None),
    ("VIDEOS", "Exports + renders", "social clips, Blender renders,\nsound effects", "folder",
     ROOT / "production" / "EP01_hand_computer", None),
    ("GITHUB", "Online repository", "AvishekDangal804/Quantix01", "web",
     "https://github.com/AvishekDangal804/Quantix01", None),
]

ACCENT = (250, 228, 196)
WHITE = (246, 246, 246)
GREY = (165, 165, 170)
GREEN = (200, 236, 200)


class Hub:
    def __init__(self):
        self.T = TextRenderer(1.0)
        self.hover = None
        self.procs = {}
        self.flash = {}
        self.msg, self.msg_t = "", 0.0
        self.rects = []
        cols, gap, x0, y0 = 3, 22, 48, 150
        cw = (W - 2 * x0 - (cols - 1) * gap) // cols
        ch = 158
        for i in range(len(CARDS)):
            r, c = divmod(i, cols)
            self.rects.append((x0 + c * (cw + gap), y0 + r * (ch + gap), cw, ch))
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W * 0.5) / W) ** 2 + ((yy - H * 0.3) / H) ** 2)
        bg = np.clip(1.0 - d * 1.3, 0, 1)[..., None]
        self.bg = (np.array([12, 10, 9], np.float32) + bg * np.array([42, 30, 22], np.float32)).astype(np.uint8)

    # ------------------------------------------------------------------ actions
    def launch(self, i):
        title, _, _, kind, target, cwd = CARDS[i]
        self.flash[i] = time.time()
        try:
            if kind == "folder":
                Path(target).mkdir(parents=True, exist_ok=True)
                if sys.platform.startswith("win"):
                    os.startfile(str(target))                          # noqa: S606
                self.say(f"OPENED {title}")
            elif kind == "web":
                webbrowser.open(target)
                self.say("OPENING GITHUB")
            else:
                p = self.procs.get(i)
                if p is not None and p.poll() is None:
                    self.say(f"{title} IS ALREADY RUNNING")
                    return
                flags = NEW_CONSOLE
                self.procs[i] = subprocess.Popen(target, cwd=str(cwd), creationflags=flags)
                self.say(f"STARTING {title} ...")
        except Exception as exc:                                       # noqa: BLE001
            self.say(f"COULD NOT START {title}: {exc}")

    def say(self, text):
        self.msg, self.msg_t = text, time.time()
        print(text)

    # ------------------------------------------------------------------ drawing
    def draw(self):
        img = self.bg.copy()
        T = self.T
        now = time.time()
        T(img, "Q U A N T I X", (W // 2, 58), 30, WHITE, "mm", spacing=8)
        T(img, "beyond the possible.", (W // 2, 96), 12, GREY, "mm", spacing=4)
        for i, ((title, sub, desc, kind, _, _), rect) in enumerate(zip(CARDS, self.rects)):
            x, y, w, h = rect
            hot = self.hover == i
            running = self.procs.get(i) is not None and self.procs[i].poll() is None
            glass(img, rect, 16, opacity=0.78 if hot else 0.7, blur=False)
            k = max(0.0, 1 - (now - self.flash.get(i, 0)) / 0.6)
            edge = tuple(int(a + (b - a) * k) for a, b in zip((ACCENT if hot else (110, 106, 102)), WHITE))
            rounded_rect(img, rect, 16, edge, 2 if hot or k > 0 else 1)
            T(img, str(i + 1), (x + w - 22, y + 22), 12, GREY, "mm")
            T(img, title, (x + 22, y + 30), 17, WHITE, "lm", bold=True, spacing=2.5)
            T(img, sub, (x + 22, y + 56), 12, ACCENT, "lm", spacing=1)
            for j, line in enumerate(desc.split("\n")):
                T(img, line, (x + 22, y + 88 + j * 20), 12, GREY, "lm")
            tag = {"app": "OPENS A WINDOW", "console": "OPENS A CONSOLE", "folder": "OPENS THE FOLDER",
                   "web": "OPENS THE BROWSER"}[kind]
            if running:
                cv2.circle(img, (x + 28, y + h - 22), 5, GREEN, -1, cv2.LINE_AA)
                T(img, "RUNNING", (x + 40, y + h - 22), 10, GREEN, "lm", bold=True, spacing=2)
            else:
                T(img, tag, (x + 22, y + h - 22), 10, (130, 128, 128), "lm", spacing=2)
        if self.msg and now - self.msg_t < 3:
            T(img, self.msg, (W // 2, H - 30), 13, ACCENT, "mm", bold=True, spacing=2)
        else:
            T(img, "click a card or press 1-9   -   Esc closes the hub (programs keep running)",
              (W // 2, H - 30), 11, GREY, "mm", spacing=1)
        return img

    def on_mouse(self, event, x, y, flags, param):
        self.hover = None
        for i, (rx, ry, rw, rh) in enumerate(self.rects):
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                self.hover = i
        if event == cv2.EVENT_LBUTTONUP and self.hover is not None:
            self.launch(self.hover)

    def run(self):
        name = "QUANTIX HUB"
        cv2.namedWindow(name, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(name, self.on_mouse)
        while True:
            cv2.imshow(name, self.draw())
            key = cv2.waitKey(30) & 0xFF
            if key in (27, ord("q")):
                break
            if ord("1") <= key <= ord("9"):
                self.launch(key - ord("1"))
            if cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1:
                break
        cv2.destroyAllWindows()


if __name__ == "__main__":
    if "--snapshot" in sys.argv:                       # render the hub to a PNG (testing)
        hub = Hub()
        hub.hover = 2
        cv2.imwrite(sys.argv[-1], hub.draw())
    else:
        Hub().run()
