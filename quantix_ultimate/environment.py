"""
QUANTIX ULTIMATE - Stage 11 LAB
environment.py - the sci-fi room drawn behind the interface (key J / "QUANTIX ENVIRONMENT").

    - holographic floor grid in perspective, sliding towards you
    - light shafts from above (precomputed, so they cost almost nothing)
    - rotating holo rings around you (centred on your face when it is tracked)
    - radar with a sweep; your hands and the 3D objects are the blips
    - side data columns: scrolling hex code and live bar graphs
    - glitch slices when the environment switches on

Everything heavy is cached; per frame it is a few hundred cheap OpenCV calls.
"""

import math

import cv2
import numpy as np

import config
import ui_kit as K

CYAN, VIOLET, BLUE = config.CYAN, config.VIOLET, config.ELECTRIC_BLUE


class Environment:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.on = config.ENV_ENABLED
        self.t_on = -10.0
        self.rng = np.random.default_rng(3)
        self._rays = None
        self.ring_center = np.array([w * 0.5, h * 0.42])

    def toggle(self, now):
        self.on = not self.on
        self.t_on = now
        return self.on

    # -------------------------------------------------------------- cached layers
    def _light_rays(self):
        if self._rays is None:
            w, h = self.w, self.h
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            layer = np.zeros((h, w), np.float32)
            for cx, width, k in ((0.22, 0.07, 0.8), (0.5, 0.12, 1.0), (0.78, 0.06, 0.7), (0.36, 0.04, 0.5)):
                # shafts fan out downwards from a point above the frame
                src_x, src_y = cx * w, -0.35 * h
                ang = np.arctan2(xx - src_x, yy - src_y)
                a0 = math.atan2((cx - 0.5) * 0.25 * w, h)
                shaft = np.exp(-((ang - a0) / width) ** 2)
                fall = np.clip(1.1 - yy / (h * 0.9), 0, 1)
                layer += shaft * fall * k
            layer = np.clip(layer, 0, 1)
            col = np.array(BLUE, np.float32) * 0.32
            self._rays = (layer[..., None] * col).astype(np.uint8)
        return self._rays

    # -------------------------------------------------------------- drawing
    def draw_back(self, canvas, glow, now, face_center=None):
        """Behind everything (after the camera background)."""
        if not self.on:
            return
        cv2.add(canvas, self._light_rays(), dst=canvas)
        self._floor(canvas, glow, now)
        if face_center is not None:
            self.ring_center += (np.array(face_center, float) - self.ring_center) * 0.15
        self._rings(canvas, glow, now)
        self._columns(canvas, now)

    def _floor(self, canvas, glow, now):
        w, h, s = self.w, self.h, self.s
        horizon = int(h * 0.66)
        vp = (w // 2, int(h * 0.30))                      # vanishing point
        bottom = h
        # radial lines
        for i in range(-12, 13):
            xb = w / 2 + i * w * 0.11
            t = (horizon - vp[1]) / (bottom - vp[1])
            xh = vp[0] + (xb - vp[0]) * t
            k = 0.5 if i % 3 else 0.9
            cv2.line(canvas, (int(xh), horizon), (int(xb), bottom), K.scale(CYAN, 0.45 * k), 1, cv2.LINE_AA)
        # horizontal lines sliding towards the viewer
        speed = 0.35
        for j in range(10):
            z = ((j + (now * speed) % 1.0) / 10.0)           # 0 far .. 1 near
            y = int(horizon + (bottom - horizon) * z ** 2.2)
            a = 0.15 + 0.6 * z
            cv2.line(canvas, (0, y), (w, y), K.scale(CYAN, 0.5 * a), 1, cv2.LINE_AA)
            if j % 3 == 0:
                cv2.line(glow, (0, y), (w, y), K.scale(BLUE, 0.3 * a), max(2, int(3 * s)))
        cv2.line(glow, (0, horizon), (w, horizon), K.scale(CYAN, 0.5), max(2, int(3 * s)), cv2.LINE_AA)
        cv2.line(canvas, (0, horizon), (w, horizon), K.scale(CYAN, 0.6), 1, cv2.LINE_AA)

    def _rings(self, canvas, glow, now):
        s = self.s
        cx, cy = int(self.ring_center[0]), int(self.ring_center[1] + 170 * s)
        for i, (rx, ry, sp, col) in enumerate(((330, 70, 0.5, CYAN), (390, 88, -0.35, VIOLET),
                                               (455, 104, 0.22, BLUE))):
            rx, ry = int(rx * s), int(ry * s)
            a0 = math.degrees(now * sp)
            for k in range(6):                                   # dashed segments
                st = a0 + k * 60
                cv2.ellipse(canvas, (cx, cy), (rx, ry), 0, st, st + 38, K.scale(col, 0.8), max(1, int(2 * s)), cv2.LINE_AA)
                cv2.ellipse(glow, (cx, cy), (rx, ry), 0, st, st + 38, K.scale(col, 0.55), max(3, int(6 * s)))
            # a small marker running along each ring
            ang = math.radians(a0 * 1.7 + i * 90)
            p = (int(cx + rx * math.cos(ang)), int(cy + ry * math.sin(ang)))
            cv2.circle(glow, p, int(7 * s), col, -1, cv2.LINE_AA)
            cv2.circle(canvas, p, max(2, int(3 * s)), config.WHITE, -1, cv2.LINE_AA)

    def _columns(self, canvas, now):
        """Thin data columns at the far left / right edges."""
        w, h, s = self.w, self.h, self.s
        # bars (right edge, above the hints bar)
        x0 = w - int(70 * s)
        base = h - int(60 * s)
        for i in range(12):
            v = 0.5 + 0.5 * math.sin(now * (1.3 + i * 0.37) + i)
            bh = int((10 + 50 * v) * s)
            x = x0 + i * int(5 * s)
            cv2.rectangle(canvas, (x, base - bh), (x + int(3 * s), base), K.scale(CYAN, 0.35 + 0.4 * v), -1)

    def draw_radar(self, canvas, glow, now, T, blips):
        """Radar at the bottom-right. blips: list of (x, y, color) in frame pixels."""
        if not self.on:
            return
        w, h, s = self.w, self.h, self.s
        r = int(62 * s)
        c = (w - r - int(90 * s), h - r - int(58 * s))
        K.glass(canvas, (c[0] - r, c[1] - r, 2 * r, 2 * r), r, opacity=0.55, blur=False)
        for k in (1.0, 0.66, 0.33):
            cv2.circle(canvas, c, int(r * k), K.scale(CYAN, 0.45), 1, cv2.LINE_AA)
        cv2.line(canvas, (c[0] - r, c[1]), (c[0] + r, c[1]), K.scale(CYAN, 0.3), 1)
        cv2.line(canvas, (c[0], c[1] - r), (c[0], c[1] + r), K.scale(CYAN, 0.3), 1)
        a = now * 2.2
        for k in range(14):                                     # fading sweep
            aa = a - k * 0.05
            p = (int(c[0] + r * math.cos(aa)), int(c[1] + r * math.sin(aa)))
            cv2.line(canvas, c, p, K.scale(CYAN, 0.8 * (1 - k / 14)), 1, cv2.LINE_AA)
        for x, y, col in blips:
            bx = int(c[0] + (x / w - 0.5) * 2 * r * 0.9)
            by = int(c[1] + (y / h - 0.5) * 2 * r * 0.9)
            cv2.circle(glow, (bx, by), int(6 * s), col, -1, cv2.LINE_AA)
            cv2.circle(canvas, (bx, by), max(2, int(2.5 * s)), config.WHITE, -1, cv2.LINE_AA)
        if T is not None:
            T(canvas, "RADAR", (c[0], c[1] - r - int(8 * s)), 9, CYAN, "mb", bold=True, spacing=2)

    def glitch(self, canvas, now):
        """A short glitch right after switching the environment on or off."""
        age = now - self.t_on
        if age > 0.35 or age < 0:
            return canvas
        h = canvas.shape[0]
        out = canvas.copy()
        rng = self.rng
        for _ in range(7):
            y = int(rng.integers(0, h - 20))
            hh = int(rng.integers(6, 28))
            dx = int(rng.integers(-40, 40) * (1 - age / 0.35))
            out[y:y + hh] = np.roll(canvas[y:y + hh], dx, axis=1)
        b, g, r = cv2.split(out)
        r = np.roll(r, int(6 * (1 - age / 0.35)), axis=1)
        return cv2.merge([b, g, r])
