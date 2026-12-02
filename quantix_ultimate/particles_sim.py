"""
QUANTIX ULTIMATE - Stage 11 LAB
particles_sim.py - three hand-controlled particle simulations (key Z / "QUANTIX SWARM",
"QUANTIX GALAXY", "QUANTIX SMOKE"; Z cycles OFF -> SWARM -> GALAXY -> SMOKE -> OFF).

    SWARM   900 magnetic particles orbit your index fingertip.
            PINCH = pull them tight, OPEN PALM = blast them outwards.
    GALAXY  a 2 400-star spiral galaxy. Move your hand across it to spin it,
            PINCH to drag it, the stars nearest your finger glow.
    SMOKE   real-time fluid smoke: stir it with your fingertip (a small grid
            fluid solver with advection, swirl and fading).

All particles are numpy arrays drawn straight into the image (no Python loop per
particle), so it stays fast.
"""

import math

import cv2
import numpy as np

import ui_kit as K
from gestures import PINCH

MODES = ["OFF", "SWARM", "GALAXY", "SMOKE"]


def _splat(img, xs, ys, color, size=1):
    """Add points straight into an image (vectorised, clipped)."""
    h, w = img.shape[:2]
    xs = xs.astype(np.int32)
    ys = ys.astype(np.int32)
    ok = (xs >= 0) & (xs < w - size) & (ys >= 0) & (ys < h - size)
    xs, ys = xs[ok], ys[ok]
    col = np.asarray(color, np.uint8)
    for dx in range(size):
        for dy in range(size):
            img[ys + dy, xs + dx] = np.maximum(img[ys + dy, xs + dx], col)


class ParticleLab:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.mode = "OFF"
        self.rng = np.random.default_rng(9)
        self.prev_tip = None
        self.prev_t = None
        self._init_swarm()
        self._init_galaxy()
        self._init_smoke()

    def set_mode(self, mode):
        self.mode = mode
        if mode == "SWARM":
            self._init_swarm()
        elif mode == "SMOKE":
            self._init_smoke()
        return mode

    def cycle(self):
        return self.set_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])

    # ================================================================ swarm
    def _init_swarm(self, n=1400):
        w, h, rng = self.w, self.h, self.rng
        self.sp = np.stack([rng.uniform(0, w, n), rng.uniform(0, h, n)], 1).astype(np.float32)
        self.sv = rng.normal(0, 40, (n, 2)).astype(np.float32)
        self.sk = rng.uniform(0.6, 1.4, n).astype(np.float32)      # personal orbit radius
        self.swarm_mode = "ORBIT"

    def _swarm(self, dt, tip, pose, five):
        s = self.s
        p, v = self.sp, self.sv
        target = np.array(tip if tip is not None else (self.w / 2, self.h / 2), np.float32)
        d = target - p
        dist = np.linalg.norm(d, axis=1, keepdims=True) + 1e-3
        n = d / dist
        tang = np.stack([-n[:, 1], n[:, 0]], 1)
        if five:
            self.swarm_mode = "BURST"
            acc = -n * (2400 * s) * np.exp(-dist / (300 * s))         # repel
            acc += tang * 300 * s
        elif pose == PINCH:
            self.swarm_mode = "COLLAPSE"
            acc = n * (5000 * s) * np.clip(dist / (120 * s), 0.2, 3) + tang * 900 * s
        else:
            self.swarm_mode = "ORBIT"
            ring = 90 * s * self.sk[:, None]
            acc = n * (dist - ring) * 14.0 + tang * 1100 * s * np.clip(80 * s / dist, 0.2, 2.5)
        if tip is None:
            acc *= 0.25
        v += acc * dt
        v *= math.exp(-2.4 * dt)
        speed = np.linalg.norm(v, axis=1, keepdims=True)
        lim = 2600 * s
        v[:] = np.where(speed > lim, v / speed * lim, v)
        p += v * dt
        np.clip(p[:, 0], -50, self.w + 50, out=p[:, 0])
        np.clip(p[:, 1], -50, self.h + 50, out=p[:, 1])

    def _draw_swarm(self, canvas, glow):
        sp = np.linalg.norm(self.sv, axis=1)
        fast = sp > 700 * self.s
        _splat(glow, self.sp[~fast, 0], self.sp[~fast, 1], (255, 200, 40), 3)
        _splat(glow, self.sp[fast, 0], self.sp[fast, 1], (255, 90, 200), 3)
        _splat(canvas, self.sp[~fast, 0], self.sp[~fast, 1], (255, 240, 170), 2)
        _splat(canvas, self.sp[fast, 0], self.sp[fast, 1], (255, 160, 240), 2)

    # ================================================================ galaxy
    def _init_galaxy(self, n=3200):
        rng = self.rng
        arms = 3
        r = rng.exponential(0.38, n).clip(0.03, 1.25)
        arm = rng.integers(0, arms, n)
        theta = arm * 2 * math.pi / arms + r * 4.2 + rng.normal(0, 0.28, n) * (0.4 + r)
        self.g_r = r.astype(np.float32)
        self.g_t = theta.astype(np.float32)
        self.g_h = rng.normal(0, 0.03, n).astype(np.float32)
        self.g_col = np.where(r[:, None] < 0.18, (180, 230, 255),           # warm core
                              np.where((arm % 2 == 0)[:, None], (255, 210, 120), (255, 130, 220))).astype(np.uint8)
        self.g_center = np.array([self.w * 0.58, self.h * 0.48], np.float32)
        self.g_spin = 0.25
        self.g_scale = 300 * self.s
        self.g_tilt = 0.45

    def _galaxy(self, dt, tip, pose, hand_vx):
        if tip is not None:
            near = np.linalg.norm(np.array(tip) - self.g_center) < self.g_scale * 1.3
            if pose == PINCH:
                self.g_center += (np.array(tip, np.float32) - self.g_center) * min(1.0, dt * 10)
            elif near and hand_vx is not None:
                self.g_spin = float(np.clip(self.g_spin + hand_vx / (self.g_scale * 3) * dt * 4, -3, 3))
        self.g_spin += (0.25 - self.g_spin) * min(1.0, dt * 0.6)          # settles back
        # inner stars orbit faster (flat-ish rotation curve)
        self.g_t += (self.g_spin * dt * (1.2 / (0.25 + self.g_r))).astype(np.float32)

    def _draw_galaxy(self, canvas, glow, tip):
        c, S = self.g_center, self.g_scale
        x = c[0] + np.cos(self.g_t) * self.g_r * S
        y = c[1] + (np.sin(self.g_t) * self.g_r * math.cos(self.g_tilt) + self.g_h) * S * 0.75
        cv2.circle(glow, (int(c[0]), int(c[1])), int(S * 0.16), (120, 200, 255), -1, cv2.LINE_AA)
        cv2.circle(canvas, (int(c[0]), int(c[1])), int(S * 0.05), (210, 240, 255), -1, cv2.LINE_AA)
        _splat(glow, x, y, (200, 150, 60), 3)
        cols = self.g_col
        if tip is not None:                                                 # stars near the finger light up
            d = np.hypot(x - tip[0], y - tip[1])
            hot = d < 90 * self.s
            _splat(glow, x[hot], y[hot], (255, 255, 255), 4)
        h, w = canvas.shape[:2]
        xi, yi = x.astype(np.int32), y.astype(np.int32)
        ok = (xi >= 0) & (xi < w - 1) & (yi >= 0) & (yi < h - 1)
        yy, xx, cc = yi[ok], xi[ok], cols[ok]
        for dy, dx in ((0, 0), (1, 0), (0, 1), (1, 1)):
            canvas[yy + dy, xx + dx] = np.maximum(canvas[yy + dy, xx + dx], cc)

    # ================================================================ smoke
    def _init_smoke(self):
        self.gw, self.gh = 160, 90
        self.dens = np.zeros((self.gh, self.gw, 3), np.float32)
        self.vel = np.zeros((self.gh, self.gw, 2), np.float32)
        gx, gy = np.meshgrid(np.arange(self.gw, dtype=np.float32), np.arange(self.gh, dtype=np.float32))
        self.grid = (gx, gy)
        self.hue = 0.0

    def _smoke(self, dt, tip, tip_v, pose):
        gw = self.gw
        k = gw / self.w
        if tip is not None:
            cx, cy = tip[0] * k, tip[1] * k
            gx, gy = self.grid
            blob = np.exp(-((gx - cx) ** 2 + (gy - cy) ** 2) / (2 * 2.5 ** 2))[..., None]
            if tip_v is not None:
                self.vel += blob * (np.array(tip_v, np.float32) * k * 0.9)
            self.hue = (self.hue + dt * 0.15) % 1.0
            col = np.array([0.5 + 0.5 * math.cos(2 * math.pi * (self.hue + o)) for o in (0.0, 0.33, 0.66)],
                           np.float32)
            amount = 3.0 if pose == PINCH else 1.2
            self.dens += blob * col * amount * dt * 30
        # semi-Lagrangian advection of velocity and density
        gx, gy = self.grid
        mx = (gx - self.vel[..., 0] * dt).astype(np.float32)
        my = (gy - self.vel[..., 1] * dt).astype(np.float32)
        self.vel = cv2.remap(self.vel, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        self.dens = cv2.remap(self.dens, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        # swirl (vorticity-ish) + diffusion + buoyancy + fade
        self.vel = cv2.GaussianBlur(self.vel, (0, 0), 1.0)
        self.vel[..., 1] -= self.dens.sum(axis=2) * 4.0 * dt                # hot smoke rises
        self.vel *= math.exp(-0.6 * dt)
        self.dens = cv2.GaussianBlur(self.dens, (0, 0), 0.6)
        self.dens *= math.exp(-0.45 * dt)
        np.clip(self.dens, 0, 2.0, out=self.dens)

    def _draw_smoke(self, canvas, glow):
        h, w = canvas.shape[:2]
        img = np.clip(self.dens * 160, 0, 255).astype(np.uint8)
        big = cv2.resize(img, (w, h), interpolation=cv2.INTER_LINEAR)
        cv2.add(canvas, big, dst=canvas)
        cv2.addWeighted(glow, 1.0, big, 0.4, 0, dst=glow)

    # ================================================================ frame
    def update(self, gf, dt, now):
        if self.mode == "OFF":
            self.prev_tip = None
            return
        tip = None
        pose = None
        five = False
        if gf is not None and gf.hand_present and gf.pts is not None:
            tip = (float(gf.pts[8][0]), float(gf.pts[8][1]))
            pose = gf.pose
            five = gf.five_open
        tip_v = None
        if tip is not None and self.prev_tip is not None and self.prev_t is not None and now > self.prev_t:
            tip_v = ((tip[0] - self.prev_tip[0]) / (now - self.prev_t),
                     (tip[1] - self.prev_tip[1]) / (now - self.prev_t))
        self.prev_tip, self.prev_t = tip, now
        dt = min(dt, 0.05)
        if self.mode == "SWARM":
            self._swarm(dt, tip, pose, five)
        elif self.mode == "GALAXY":
            self._galaxy(dt, tip, pose, tip_v[0] if tip_v else None)
        elif self.mode == "SMOKE":
            self._smoke(dt, tip, tip_v, pose)
        self._tip = tip

    def draw(self, canvas, glow, now, T=None):
        if self.mode == "OFF":
            return
        if self.mode == "SWARM":
            self._draw_swarm(canvas, glow)
            label = f"SWARM // {self.swarm_mode}  (PINCH pull, OPEN PALM burst)"
        elif self.mode == "GALAXY":
            self._draw_galaxy(canvas, glow, getattr(self, "_tip", None))
            label = f"GALAXY // SPIN {self.g_spin:+.2f}  (sweep your hand to spin, PINCH to move)"
        else:
            self._draw_smoke(canvas, glow)
            label = "SMOKE // FLUID SIM  (stir with your finger, PINCH = more smoke)"
        if T is not None:
            T(canvas, label, (self.w // 2, self.h - int(56 * self.s)), 11, K.CYAN, "mm", bold=True, spacing=1.5)
