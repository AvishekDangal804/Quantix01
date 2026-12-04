"""
QUANTIX ULTIMATE - Stage 7
fx.py - cinematic background, particles, bursts, fingertip trails,
hand skeleton and bloom (glow).

Glow works like this: neon shapes are drawn twice, thin on the frame and
thick on a separate "glow" layer.  The glow layer is blurred at quarter
resolution (cheap) and added on top, which gives a soft bloom.
"""

import math
import time
from collections import deque

import cv2
import numpy as np

import config

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]
FINGERTIPS = (4, 8, 12, 16, 20)


def _mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


class Background:
    """Darkened camera image with a vignette and a cool tint."""

    def __init__(self, w, h):
        self.resize(w, h)

    def resize(self, w, h):
        self.w, self.h = w, h
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
        vig = np.clip(1.0 - 0.45 * d ** 2, 0.25, 1.0) * config.BACKGROUND_DIM
        tint = (np.array([1.03, 1.0, 0.97], np.float32) if config.THEME == "glass"   # B, G, R
                else np.array([1.08, 1.0, 0.9], np.float32))
        self.mask = np.clip(vig[..., None] * tint * 255, 0, 255).astype(np.uint8)

    def apply(self, frame):
        if frame.shape[1] != self.w or frame.shape[0] != self.h:
            self.resize(frame.shape[1], frame.shape[0])
        return cv2.multiply(frame, self.mask, scale=1 / 255.0)


class ParticleField:
    """Slow floating dust with depth: far particles are small and dim."""

    def __init__(self, w, h, count=None, seed=7):
        self.rng = np.random.default_rng(seed)
        self.n = count or config.PARTICLE_COUNT
        self.resize(w, h)

    def resize(self, w, h):
        self.w, self.h = w, h
        r = self.rng
        self.x = r.uniform(0, w, self.n)
        self.y = r.uniform(0, h, self.n)
        self.z = r.uniform(0.2, 1.0, self.n)               # depth 0.2 far .. 1 near
        self.phase = r.uniform(0, 2 * math.pi, self.n)
        self.violet = r.random(self.n) < 0.3

    def update(self, dt):
        s = self.h / 720.0
        self.y -= (8 + 30 * self.z) * s * dt
        wrap = self.y < -5
        self.y[wrap] = self.h + 5
        self.x[wrap] = self.rng.uniform(0, self.w, wrap.sum())

    def draw(self, frame, glow, now):
        s = self.h / 720.0
        xs = self.x + np.sin(now * 0.7 + self.phase) * 10 * s * self.z
        tw = 0.55 + 0.45 * np.sin(now * 2.0 + self.phase * 3)
        for i in range(self.n):
            col = config.VIOLET if self.violet[i] else config.CYAN
            k = (0.25 + 0.75 * self.z[i]) * tw[i]
            c = tuple(int(v * k) for v in col)
            p = (int(xs[i]), int(self.y[i]))
            rad = max(1, int((0.6 + 1.8 * self.z[i]) * s))
            cv2.circle(frame, p, rad, c, -1, cv2.LINE_AA)
            if self.z[i] > 0.75:
                cv2.circle(glow, p, rad * 3, c, -1, cv2.LINE_AA)


class Bursts:
    """Short particle explosions for select / spawn / delete / swipe."""

    def __init__(self):
        self.p = []          # [x, y, vx, vy, life, max_life, color]
        self.rng = np.random.default_rng(3)

    def emit(self, x, y, color=None, n=28, speed=260, scale=1.0):
        for _ in range(n):
            a = self.rng.uniform(0, 2 * math.pi)
            v = self.rng.uniform(0.3, 1.0) * speed * scale
            life = self.rng.uniform(0.35, 0.8)
            col = color or (config.CYAN if self.rng.random() < 0.6 else config.VIOLET)
            self.p.append([x, y, math.cos(a) * v, math.sin(a) * v, life, life, col])

    def update(self, dt):
        damp = math.exp(-3.5 * dt)
        for q in self.p:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[2] *= damp
            q[3] *= damp
            q[4] -= dt
        self.p = [q for q in self.p if q[4] > 0]

    def draw(self, frame, glow, s=1.0):
        for x, y, _, _, life, max_life, col in self.p:
            k = life / max_life
            c = tuple(int(v * k) for v in col)
            p = (int(x), int(y))
            cv2.circle(frame, p, max(1, int(2 * s)), c, -1, cv2.LINE_AA)
            cv2.circle(glow, p, max(2, int(5 * s * k)), c, -1, cv2.LINE_AA)


class Trail:
    """Neon trail behind the index fingertip."""

    def __init__(self):
        self.pts = deque()

    def add(self, point, now):
        if point is not None:
            self.pts.append((now, float(point[0]), float(point[1])))
        while self.pts and now - self.pts[0][0] > config.TRAIL_SECONDS:
            self.pts.popleft()

    def clear(self):
        self.pts.clear()

    def draw(self, frame, glow, now, s=1.0):
        if len(self.pts) < 2:
            return
        pts = list(self.pts)
        for (t0, x0, y0), (t1, x1, y1) in zip(pts, pts[1:]):
            age = (now - t1) / config.TRAIL_SECONDS
            k = max(0.0, 1.0 - age)
            col = _mix(config.VIOLET, config.CYAN, k)
            col = tuple(int(c * k) for c in col)
            w = max(1, int((1 + 5 * k) * s))
            p0, p1 = (int(x0), int(y0)), (int(x1), int(y1))
            cv2.line(glow, p0, p1, col, w * 3, cv2.LINE_AA)
            cv2.line(frame, p0, p1, col, w, cv2.LINE_AA)


def draw_hand(frame, glow, pts, state, s=1.0):
    """Neon skeleton. Violet while grabbing / rotating / zooming."""
    if pts is None:
        return
    p = [(int(x), int(y)) for x, y in pts[:, :2]]
    active = state in ("GRAB", "ROTATE", "ZOOM")
    if config.THEME == "glass":                    # Stage 12: fine, quiet line-art
        col = config.VIOLET if active else config.WHITE
        lines = [np.array([p[a], p[b]], np.int32) for a, b in HAND_CONNECTIONS]
        cv2.polylines(frame, lines, False, tuple(int(c * 0.55) for c in col), 1, cv2.LINE_AA)
        for i in FINGERTIPS:
            cv2.circle(frame, p[i], max(2, int(3 * s)), col, -1, cv2.LINE_AA)
            cv2.circle(glow, p[i], int(7 * s), tuple(int(c * 0.35) for c in col), -1, cv2.LINE_AA)
        return
    col = config.VIOLET if active else config.CYAN
    thin = max(1, int(2 * s))
    for a, b in HAND_CONNECTIONS:
        cv2.line(glow, p[a], p[b], col, thin * 4, cv2.LINE_AA)
        cv2.line(frame, p[a], p[b], col, thin, cv2.LINE_AA)
    for i, q in enumerate(p):
        if i in FINGERTIPS:
            cv2.circle(glow, q, int(9 * s), col, -1, cv2.LINE_AA)
            cv2.circle(frame, q, max(2, int(5 * s)), config.WHITE, -1, cv2.LINE_AA)
        else:
            cv2.circle(frame, q, max(1, int(3 * s)), config.WHITE, -1, cv2.LINE_AA)


def apply_bloom(frame, glow, strength=None):
    """Blur the glow layer at quarter resolution and add it to the frame."""
    strength = config.BLOOM_STRENGTH if strength is None else strength
    h, w = frame.shape[:2]
    half = cv2.resize(glow, (max(1, w // 2), max(1, h // 2)), interpolation=cv2.INTER_LINEAR)
    small = cv2.resize(half, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_LINEAR)
    small = cv2.GaussianBlur(small, (0, 0), 3.0)
    bloom = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    if strength != 1.0:
        bloom = cv2.convertScaleAbs(bloom, alpha=strength)
    return cv2.add(frame, bloom)


class FX:
    """Bundles all effects so main.py stays short."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.background = Background(w, h)
        self.particles = ParticleField(w, h)
        self.bursts = Bursts()
        self.trail = Trail()
        self.glow = np.zeros((h, w, 3), np.uint8)

    def new_glow(self):
        self.glow[:] = 0
        return self.glow

    def update(self, dt):
        self.particles.update(dt)
        self.bursts.update(dt)

    def burst(self, x, y, color=None, n=28):
        self.bursts.emit(x, y, color, n=n, scale=self.s)


if __name__ == "__main__":
    # quick visual check without a camera
    fx = FX(1280, 720)
    img = np.full((720, 1280, 3), 90, np.uint8)
    base = fx.background.apply(img)
    g = fx.new_glow()
    fx.particles.draw(base, g, time.perf_counter())
    out = apply_bloom(base, g)
    print("fx ok", out.shape)


# ====================================================================== Stage 8
class EnergyRings:
    """Expanding rings for clicks, key presses and spawns."""

    def __init__(self):
        self.rings = []          # (x, y, t0, color, max_radius)

    def emit(self, x, y, now, color=None, radius=48):
        self.rings.append((float(x), float(y), now, color or config.CYAN, radius))
        self.rings = self.rings[-24:]

    def draw(self, frame, glow, now, s=1.0, life=0.45):
        alive = []
        for x, y, t0, col, rmax in self.rings:
            k = (now - t0) / life
            if k >= 1.0:
                continue
            alive.append((x, y, t0, col, rmax))
            ease = 1 - (1 - k) ** 3
            r = int((8 + rmax * ease) * s)
            c = tuple(int(v * (1 - k)) for v in col)
            cv2.circle(frame, (int(x), int(y)), r, c, max(1, int(2 * s)), cv2.LINE_AA)
            cv2.circle(glow, (int(x), int(y)), r, c, max(3, int(6 * s)), cv2.LINE_AA)
        self.rings = alive


def scanline(frame, glow, rect, now, period=5.0, color=None, s=1.0):
    """A soft horizontal scan line sweeping down a rectangle."""
    x, y, w, h = [int(v) for v in rect]
    k = (now % period) / period
    if k > 0.55:                      # line visible for the first half, then rests
        return
    yy = y + int(h * (k / 0.55))
    col = color or config.CYAN_SOFT
    fade = math.sin(math.pi * k / 0.55)
    c = tuple(int(v * fade * 0.8) for v in col)
    cv2.line(frame, (x, yy), (x + w, yy), c, 1, cv2.LINE_AA)
    cv2.line(glow, (x, yy), (x + w, yy), c, max(2, int(6 * s)), cv2.LINE_AA)


_PERIM = {}


def _perimeter(rect, r, n=160):
    """Points around a rounded rectangle (cached by size)."""
    x, y, w, h = [int(v) for v in rect]
    key = (w, h, int(r), n)
    if key not in _PERIM:
        r = max(1, min(int(r), w // 2, h // 2))
        pts = []
        segs = [((r, 0), (w - r, 0)), None, ((w, r), (w, h - r)), None,
                ((w - r, h), (r, h)), None, ((0, h - r), (0, r)), None]
        corners = [(w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)]
        for i in range(4):
            (ax, ay), (bx, by) = segs[i * 2]
            for t in np.linspace(0, 1, 12, endpoint=False):
                pts.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            cx, cy, a0 = corners[i]
            for t in np.linspace(0, 90, 6, endpoint=False):
                a = math.radians(a0 + t)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        _PERIM[key] = np.array(pts, np.float32)
    return _PERIM[key] + np.array([x, y], np.float32)


def border_runner(frame, glow, rect, r, now, color=None, speed=0.18, length=0.12, s=1.0):
    """A bright light segment travelling around a panel border."""
    pts = _perimeter(rect, r)
    n = len(pts)
    start = int((now * speed % 1.0) * n)
    count = max(2, int(n * length))
    idx = [(start + i) % n for i in range(count)]
    seg = pts[idx].astype(np.int32)
    col = color or config.CYAN
    for i in range(len(seg) - 1):
        k = (i + 1) / len(seg)
        c = tuple(int(v * k) for v in col)
        cv2.line(frame, tuple(seg[i]), tuple(seg[i + 1]), c, max(1, int(2 * s)), cv2.LINE_AA)
        cv2.line(glow, tuple(seg[i]), tuple(seg[i + 1]), c, max(3, int(7 * s)), cv2.LINE_AA)
