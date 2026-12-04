"""
QUANTIX ULTIMATE - Stage 8
boot.py - the animated start-up sequence (skip with SPACE).

The status lines show real start-up results (camera size, model file, sound).
"""


import cv2
import numpy as np

import config
import fx as fx_mod
import ui_kit as K


def _ease(k):
    k = min(max(k, 0.0), 1.0)
    return 1 - (1 - k) ** 3


class Boot:
    def __init__(self, s, T):
        self.s, self.T = s, T
        self.t0 = None
        self.lines = []
        self.duration = config.BOOT_SECONDS

    def start(self, now, lines):
        """lines: list of (label, value, ok)."""
        self.t0 = now
        self.lines = lines

    def skip(self):
        self.t0 = None

    def active(self, now):
        return self.t0 is not None and now - self.t0 < self.duration

    def draw(self, frame, now):
        if not self.active(now):
            return frame
        if config.THEME == "glass":
            return self._draw_glass(frame, now)
        s, T = self.s, self.T
        h, w = frame.shape[:2]
        k = (now - self.t0) / self.duration
        # backdrop: fully dark, then fades away to reveal the interface
        dark = 1.0 if k < 0.78 else max(0.0, 1 - (k - 0.78) / 0.22)
        out = (frame.astype(np.float32) * (1 - dark) + np.array((8, 4, 2), np.float32) * dark)
        out = out.astype(np.uint8)
        fade = 1.0 if k < 0.8 else max(0.0, 1 - (k - 0.8) / 0.2)
        glow = np.zeros_like(out)
        cx, cy = w // 2, int(h * 0.36)

        # energy rings
        for i, (rad, spd, arc) in enumerate([(120, 60, 250), (92, -90, 200), (150, 35, 120)]):
            e = _ease(k / 0.25 - i * 0.15)
            if e <= 0:
                continue
            r = int(rad * s * e)
            a0 = int(now * spd) % 360
            col = K.scale(K.CYAN if i != 1 else K.VIOLET, fade)
            cv2.ellipse(out, (cx, cy), (r, r), a0, 0, arc, col, max(1, int(2 * s)), cv2.LINE_AA)
            cv2.ellipse(glow, (cx, cy), (r, r), a0, 0, arc, col, max(3, int(7 * s)), cv2.LINE_AA)

        # logo letters appear one by one
        name = config.APP_NAME
        size = 54
        spacing = 14
        full_w = T.size(name, size, bold=True, spacing=spacing)[0]
        x = cx - full_w // 2
        for i, ch in enumerate(name):
            e = _ease((k - 0.1 - i * 0.035) / 0.12)
            if e > 0:
                col = K.scale(K.CYAN, fade)
                T(out, ch, (x, cy + int((1 - e) * 12 * s)), size, col, "lm", bold=True, alpha=e)
                T(glow, ch, (x, cy), size, K.scale(K.BLUE, 0.6 * e * fade), "lm", bold=True)
            x += T.size(ch, size, bold=True, spacing=0)[0] + int(spacing * s)
        e = _ease((k - 0.38) / 0.12)
        if e > 0:
            T(out, config.TAGLINE, (cx, cy + int(48 * s)), 13, K.scale(K.VIOLET, fade), "mm",
              alpha=e, spacing=6)

        # scan line sweeping the screen
        if k < 0.4:
            yy = int(h * (k / 0.4))
            cv2.line(out, (0, yy), (w, yy), K.scale(K.CYAN, 0.8 * fade), 1, cv2.LINE_AA)
            cv2.line(glow, (0, yy), (w, yy), K.CYAN, max(2, int(8 * s)), cv2.LINE_AA)

        # real start-up checks
        lx = cx - int(210 * s)
        ly = cy + int(96 * s)
        for i, (label, value, ok) in enumerate(self.lines):
            e = _ease((k - 0.42 - i * 0.06) / 0.08)
            if e <= 0:
                continue
            y = ly + i * int(24 * s)
            tag = "[ OK ]" if ok else "[ -- ]"
            T(out, tag, (lx, y), 12, K.scale(K.GREEN if ok else K.AMBER, fade), "lm", bold=True,
              alpha=e)
            T(out, label, (lx + int(64 * s), y), 12, K.scale(K.WHITE, fade), "lm", alpha=e,
              spacing=2)
            T(out, value, (lx + int(420 * s), y), 12, K.scale(K.GREY, fade), "rm", alpha=e)

        # progress bar (sequence progress, not a measurement)
        by = ly + len(self.lines) * int(24 * s) + int(16 * s)
        bw = int(420 * s)
        e = _ease((k - 0.3) / 0.5)
        cv2.rectangle(out, (lx, by), (lx + bw, by + max(2, int(3 * s))), K.scale(K.EDGE, fade), -1)
        cv2.rectangle(out, (lx, by), (lx + int(bw * e), by + max(2, int(3 * s))),
                      K.scale(K.CYAN, fade), -1)
        cv2.rectangle(glow, (lx, by - 2), (lx + int(bw * e), by + int(6 * s)), K.scale(K.CYAN, fade), -1)
        T(out, "INITIALISING VIRTUAL INTERFACE" if e < 1 else "READY", (lx, by + int(18 * s)), 10,
          K.scale(K.GREY, fade), "lm", spacing=2)
        T(out, "SPACE TO SKIP", (lx + bw, by + int(18 * s)), 10, K.scale(K.GREY, fade), "rm")
        return fx_mod.apply_bloom(out, glow, 0.9)

    # ------------------------------------------------------------------ Stage 12
    def _draw_glass(self, frame, now):
        """Quiet start: the camera image breathes in, a thin line draws itself,
        the wordmark fades up, then everything dissolves into the live view."""
        s, T = self.s, self.T
        h, w = frame.shape[:2]
        k = (now - self.t0) / self.duration
        dark = 1.0 if k < 0.6 else max(0.0, 1 - (k - 0.6) / 0.4)
        out = cv2.addWeighted(frame, 1 - 0.92 * dark, np.zeros_like(frame), 0.92 * dark, 0)
        fade = 1.0 if k < 0.7 else max(0.0, 1 - (k - 0.7) / 0.3)
        cx, cy = w // 2, int(h * 0.46)
        e = _ease(k / 0.35)
        half = int(160 * s * e)
        cv2.line(out, (cx - half, cy + int(30 * s)), (cx + half, cy + int(30 * s)),
                 K.scale(K.WHITE, 0.6 * fade), 1, cv2.LINE_AA)
        a = _ease((k - 0.12) / 0.3) * fade
        if a > 0:
            T(out, "Q U A N T I X", (cx, cy), 30, K.WHITE, "mm", spacing=6, alpha=a)
        a2 = _ease((k - 0.3) / 0.3) * fade
        if a2 > 0:
            T(out, config.TAGLINE.lower(), (cx, cy + int(56 * s)), 11, K.GREY, "mm", spacing=4, alpha=a2)
            ok = sum(1 for _, _, good in self.lines if good)
            T(out, f"{ok}/{len(self.lines)} systems ready", (cx, cy + int(80 * s)), 9, K.GREY, "mm",
              spacing=2, alpha=a2 * 0.8)
        return out
