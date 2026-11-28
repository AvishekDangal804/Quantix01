"""
QUANTIX ULTIMATE - Stage 9.1
visor.py - the VISOR SCAN effect, triggered by a one-eye wink (or key V).

    0.0 s  a reticle locks onto the winking eye
    0.25 s two scan lines sweep up and down from the eye line, leaving a faint grid
    0.5 s  everything QUANTIX knows about is tagged: hands, 3D objects, open windows
    2.6 s  the visor fades out

All tags are real: they come from the tracked hands, scene objects and windows.
"""

import math

import cv2
import numpy as np

import config
import ui_kit as K

DURATION = 2.6


class Visor:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.t0 = None
        self.eye = (w / 2, h / 3)
        self.eye_size = 30 * self.s
        self.which = ""
        self.targets = []
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.maximum(np.abs(xx - w / 2) / (w / 2), np.abs(yy - h / 2) / (h / 2))
        self.edge = np.clip((d - 0.78) / 0.22, 0, 1) ** 2          # visor rim mask

    @property
    def active(self):
        return self.t0 is not None

    def trigger(self, now, eye, eye_size=None, which="", targets=()):
        self.t0 = now
        self.eye = (float(eye[0]), float(eye[1]))
        self.eye_size = max(12.0, float(eye_size or 30 * self.s))
        self.which = which
        self.targets = list(targets)            # (label, (x, y, w, h))

    def draw(self, frame, glow, now, T):
        if self.t0 is None:
            return
        t = now - self.t0
        if t >= DURATION:
            self.t0 = None
            return
        s = self.s
        fade = min(1.0, t / 0.15) * min(1.0, (DURATION - t) / 0.4)
        ex, ey = int(self.eye[0]), int(self.eye[1])

        # visor rim tint
        k = 0.35 * fade
        tint = (self.edge[..., None] * np.array(K.CYAN, np.float32) * k).astype(np.uint8)
        cv2.add(glow, tint, dst=glow)

        # 1) reticle lock on the eye
        lock = min(1.0, t / 0.4)
        e = 1 - (1 - lock) ** 3
        size = int(self.eye_size * (6.0 - 4.4 * e))
        L = max(6, size // 3)
        col = K.scale(K.CYAN, fade)
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x, y = ex + sx * size, ey + sy * size
            cv2.line(frame, (x, y), (x - sx * L, y), col, max(1, int(2 * s)), cv2.LINE_AA)
            cv2.line(frame, (x, y), (x, y - sy * L), col, max(1, int(2 * s)), cv2.LINE_AA)
            cv2.line(glow, (x, y), (x - sx * L, y), col, max(3, int(6 * s)), cv2.LINE_AA)
        r = int(size * 0.7)
        a0 = int(now * 220) % 360
        for i in range(3):
            cv2.ellipse(frame, (ex, ey), (r, r), 0, a0 + i * 120, a0 + i * 120 + 70, K.scale(K.VIOLET, fade),
                        max(1, int(2 * s)), cv2.LINE_AA)
        if t < 0.6:                                  # brief crosshair to the screen edges
            ck = K.scale(K.CYAN_SOFT, fade * (1 - t / 0.6))
            cv2.line(frame, (0, ey), (self.w, ey), ck, 1, cv2.LINE_AA)
            cv2.line(frame, (ex, 0), (ex, self.h), ck, 1, cv2.LINE_AA)
        if lock >= 1:
            T(frame, "TARGET LOCK", (ex, ey - size - int(10 * s)), 10, K.scale(K.CYAN, fade), "mb",
              bold=True, spacing=2)

        # 2) scan lines sweeping up and down from the eye line
        st = (t - 0.25) / 1.25
        if 0 <= st <= 1.0:
            ease = 1 - (1 - st) ** 2
            up = int(ey - ease * (ey + 4))
            dn = int(ey + ease * (self.h - ey + 4))
            for yy in (up, dn):
                cv2.line(frame, (0, yy), (self.w, yy), K.scale((255, 255, 255), fade), 1, cv2.LINE_AA)
                cv2.line(glow, (0, yy), (self.w, yy), K.scale(K.CYAN, fade), max(4, int(14 * s)), cv2.LINE_AA)
            grid = K.scale(K.CYAN_SOFT, 0.35 * fade)
            step = int(48 * s)
            for gx in range(0, self.w, step):
                cv2.line(glow, (gx, up), (gx, dn), grid, 1)
            for gy in range(ey % step, self.h, step):
                if up <= gy <= dn:
                    cv2.line(glow, (0, gy), (self.w, gy), grid, 1)

        # 3) tag everything that is being tracked
        for i, (label, rect) in enumerate(self.targets):
            tk = (t - 0.5 - i * 0.09) / 0.25
            if tk <= 0:
                continue
            a = min(1.0, tk) * fade
            x, y, w, h = [int(v) for v in rect]
            pad = int(6 * s)
            x, y, w, h = x - pad, y - pad, w + 2 * pad, h + 2 * pad
            Lc = max(8, min(w, h) // 5)
            c2 = K.scale(K.VIOLET if label.startswith("HAND") else K.CYAN, a)
            for cx, cy, dx, dy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
                cv2.line(frame, (cx, cy), (cx + dx * Lc, cy), c2, max(1, int(2 * s)), cv2.LINE_AA)
                cv2.line(frame, (cx, cy), (cx, cy + dy * Lc), c2, max(1, int(2 * s)), cv2.LINE_AA)
                cv2.line(glow, (cx, cy), (cx + dx * Lc, cy), c2, max(3, int(5 * s)), cv2.LINE_AA)
            T(frame, label, (x, y - int(4 * s)), 9, c2, "lb", bold=True, spacing=1.2, alpha=a)

        # 4) readout beside the eye
        lines = ["VISOR // ONLINE",
                 f"OPTIC LINK  {self.which or 'EYE'}",
                 f"TARGETS  {len(self.targets):02d}",
                 "SCAN COMPLETE" if t > 1.6 else "SCANNING..."]
        lx = ex + int(self.eye_size * 2.4) + int(14 * s)
        if lx > self.w - int(170 * s):
            lx = ex - int(self.eye_size * 2.4) - int(180 * s)
        ly = ey - int(18 * s)
        for i, txt in enumerate(lines):
            if t < 0.35 + i * 0.18:
                continue
            T(frame, txt, (lx, ly + i * int(15 * s)), 10 if i == 0 else 9,
              K.scale(K.CYAN if i == 0 else K.WHITE, fade), "lt", bold=i == 0, spacing=1.5, alpha=fade)
