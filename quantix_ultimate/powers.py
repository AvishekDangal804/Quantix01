"""
QUANTIX ULTIMATE - Stage 10 NEXUS
powers.py - new visual powers (screen effects only; nothing physical).

    RepulsorBlast  close a fist, then PUNCH the hand open towards the camera
                   (open + palm grows ~12 %) -> blast from the palm
                   (flash, shock rings, light streaks, particles, screen shake,
                   nearby 3D objects are knocked back). Key B / say "blast".
    Hologram       a wireframe planet with rings and moons. Key G / say "hologram".
                   Hold up BOTH hands (not flat open palms): the distance between
                   them scales it, tilting the line between them rotates it,
                   moving them together drags it.
    TimeFreeze     the camera image freezes and turns ice-blue for a few seconds,
                   only your live hand skeleton keeps moving. Key T / say "freeze".
"""

import math

import cv2
import numpy as np

import config
import ui_kit as K
from gestures import FIST
from scene import _rot_x, _rot_y, _rot_z

CYAN, VIOLET, WHITE = config.CYAN, config.VIOLET, config.WHITE
BLAST_SECONDS = 0.75


# ====================================================================== repulsor blast
class RepulsorBlast:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.fist_since = None
        self.fist_end = None
        self.fist_used = False          # rotate / dismiss used the fist: no blast
        self.fist_palm = 0.0            # palm size when the fist ended (push check)
        self.last = -10.0
        self.blasts = []                # (x, y, t0, power)
        self.shake_until = 0.0
        self.count = 0
        self.rng = np.random.default_rng(11)
        self._palm_at_fist = None

    def detect(self, gf, now, blocked=False):
        """Fist held briefly, then snapped open. Returns True when a blast fires."""
        if gf is None or not gf.hand_present or gf.pts is None:
            self.fist_since = self.fist_end = None
            return False
        if gf.pose == FIST:
            self._palm_at_fist = gf.palm
            if self.fist_since is None:
                self.fist_since, self.fist_used = now, False
            if any(e[0] in ("rotate", "grab_start") for e in gf.events):
                self.fist_used = True
            self.fist_end = None
            return False
        if self.fist_since is not None:                 # the fist just ended
            held = now - self.fist_since
            ok = config.BLAST_FIST_MIN <= held <= config.BLAST_FIST_MAX and not self.fist_used
            self.fist_end = now if ok else None
            self.fist_palm = self._palm_at_fist or gf.palm
            self.fist_since = None
        if self.fist_end is not None:
            if now - self.fist_end > config.BLAST_OPEN_WINDOW:
                self.fist_end = None
            elif (gf.five_open and not blocked and now - self.last >= config.BLAST_COOLDOWN
                  and gf.palm >= self.fist_palm * config.BLAST_PUSH_GROWTH):
                self.fist_end = None
                self.fire(gf.center[0], gf.center[1], now)
                return True
        return False

    def fire(self, x, y, now, power=1.0):
        self.blasts.append((float(x), float(y), now, power))
        self.last = now
        self.shake_until = now + 0.3
        self.count += 1

    @property
    def busy(self):
        return bool(self.blasts)

    def push_objects(self, scene, x, y):
        """Knock nearby 3D objects away; they spring back to their place."""
        reach = 0.45 * self.w
        for o in scene.objects:
            if o.dying is not None or o.id == scene.grabbed_id:
                continue
            dx, dy = o.x - x, o.y - y
            d = math.hypot(dx, dy) or 1.0
            if d < reach:
                k = (1 - d / reach) * 140 * self.s
                o.x += dx / d * k
                o.y += dy / d * k
                o.spin += self.rng.normal(0, 3.0, 2)

    def draw(self, frame, glow, now, T=None):
        s = self.s
        keep = []
        for x, y, t0, p in self.blasts:
            k = (now - t0) / BLAST_SECONDS
            if k >= 1.0 or k < 0:
                continue
            keep.append((x, y, t0, p))
            c = (int(x), int(y))
            e = 1 - (1 - k) ** 3                        # ease out
            # core flash
            r = int((30 + 90 * e) * s * p)
            a = (1 - k) ** 2
            cv2.circle(glow, c, int(r * 1.6), K.scale(CYAN, a), -1, cv2.LINE_AA)
            cv2.circle(glow, c, r, K.scale(WHITE, a), -1, cv2.LINE_AA)
            cv2.circle(frame, c, max(2, int(r * 0.55 * (1 - k))), WHITE, -1, cv2.LINE_AA)
            # shock rings
            for j, delay in enumerate((0.0, 0.12, 0.24)):
                kk = (k - delay) / (1 - delay)
                if kk <= 0:
                    continue
                rr = int(40 * s + 0.55 * self.w * (1 - (1 - kk) ** 2))
                col = K.scale(CYAN if j != 1 else VIOLET, (1 - kk) ** 1.5)
                cv2.circle(frame, c, rr, col, max(1, int((3 - j) * s)), cv2.LINE_AA)
                cv2.circle(glow, c, rr, col, max(3, int(10 * s * (1 - kk))), cv2.LINE_AA)
            # light streaks
            n = 28
            for i in range(n):
                ang = i / n * 2 * math.pi + 0.3 * math.sin(t0 * 7 + i)
                r1 = (40 + 260 * e) * s
                r2 = r1 + (60 + 120 * (i % 3)) * s * (1 - k)
                p1 = (int(x + math.cos(ang) * r1), int(y + math.sin(ang) * r1))
                p2 = (int(x + math.cos(ang) * r2), int(y + math.sin(ang) * r2))
                col = K.scale(WHITE if i % 4 == 0 else CYAN, (1 - k))
                cv2.line(glow, p1, p2, col, max(2, int(5 * s)), cv2.LINE_AA)
                cv2.line(frame, p1, p2, col, max(1, int(2 * s)), cv2.LINE_AA)
            if T is not None and k < 0.6:
                T(frame, "REPULSOR // DISCHARGE", (c[0], c[1] - int((60 + 120 * e) * s)), 11,
                  CYAN, "mm", bold=True, spacing=2, alpha=1 - k / 0.6)
        self.blasts = keep

    def post(self, canvas, now):
        """Screen flash + shake, applied to the finished image."""
        if not self.blasts and now >= self.shake_until:
            return canvas
        if self.blasts:
            age = now - self.blasts[-1][2]
            if age < 0.12:
                a = 0.45 * (1 - age / 0.12)
                canvas = cv2.addWeighted(canvas, 1 - a, np.full_like(canvas, 255), a, 0)
        if now < self.shake_until:
            amp = 14 * self.s * (self.shake_until - now) / 0.3
            dx, dy = self.rng.normal(0, amp, 2)
            m = np.float32([[1, 0, dx], [0, 1, dy]])
            canvas = cv2.warpAffine(canvas, m, (canvas.shape[1], canvas.shape[0]),
                                    borderMode=cv2.BORDER_REFLECT)
        return canvas


# ====================================================================== hologram
def _planet_lines(n_lat=7, n_lon=12, seg=48):
    lines = []
    for i in range(1, n_lat):                           # latitude circles
        phi = -math.pi / 2 + i * math.pi / n_lat
        r, y = math.cos(phi), math.sin(phi)
        t = np.linspace(0, 2 * math.pi, seg + 1)
        lines.append((np.stack([r * np.cos(t), np.full_like(t, y), r * np.sin(t)], 1), "lat"))
    for j in range(n_lon):                              # meridians
        th = j * 2 * math.pi / n_lon
        t = np.linspace(-math.pi / 2, math.pi / 2, seg // 2 + 1)
        lines.append((np.stack([np.cos(t) * math.cos(th), np.sin(t), np.cos(t) * math.sin(th)], 1), "lon"))
    return lines


PLANET = _planet_lines()


class Hologram:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.active = False
        self.t_on = 0.0
        self.center = np.array([w * 0.62, h * 0.5])
        self.radius = 120 * self.s
        self.roll = 0.0
        self.yaw = 0.0
        self.pitch = 0.35
        self.controlled = False
        self.ref = None                 # (angle, dist, mid, roll, radius, center) at grab
        self.yaw_speed = 0.5

    def toggle(self, now, on=None):
        self.active = (not self.active) if on is None else on
        if self.active:
            self.t_on = now
        self.ref = None
        return self.active

    def update(self, gf, second, dt, now, blocked=False):
        """gf: primary GestureFrame, second: energy.second (SecondHand)."""
        if not self.active:
            return
        self.yaw += self.yaw_speed * dt
        two = (not blocked and gf is not None and gf.hand_present and gf.center is not None
               and second is not None and second.pts is not None and second.center is not None)
        if two:
            a = np.array(gf.center[:2], float)
            b = np.array(second.center[:2], float)
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            if a[0] > b[0]:                          # same angle whichever hand is "first"
                ang = math.atan2(a[1] - b[1], a[0] - b[0])
            dist = float(np.linalg.norm(b - a))
            mid = (a + b) / 2
            if self.ref is None:
                self.ref = (ang, dist, mid, self.roll, self.radius, self.center.copy())
            ang0, d0, m0, roll0, r0, c0 = self.ref
            d_ang = math.atan2(math.sin(ang - ang0), math.cos(ang - ang0))
            self.roll += ((roll0 + d_ang) - self.roll) * 0.35
            tr = float(np.clip(r0 * dist / max(d0, 1.0), 50 * self.s, 0.42 * self.h))
            self.radius += (tr - self.radius) * 0.3
            tc = c0 + (mid - m0)
            self.center += (tc - self.center) * 0.3
            self.yaw_speed += (0.15 - self.yaw_speed) * 0.1   # calm spin while held
            self.controlled = True
        else:
            if self.controlled:
                self.yaw_speed = 0.9                          # release flick
            self.yaw_speed += (0.5 - self.yaw_speed) * min(1.0, dt * 1.5)
            self.ref = None
            self.controlled = False

    def draw(self, frame, glow, now, T=None):
        if not self.active:
            return
        s = self.s
        grow = min(1.0, (now - self.t_on) / 0.6)
        grow = 1 + 2.70158 * (grow - 1) ** 3 + 1.70158 * (grow - 1) ** 2
        R = self.radius * max(grow, 0.01)
        cx, cy = self.center
        rot = _rot_z(self.roll) @ _rot_x(self.pitch) @ _rot_y(self.yaw)
        thin = max(1, int(round(1.5 * s)))
        # planet grid
        for pts, kind in PLANET:
            v = pts @ rot.T
            persp = 3.5 / (3.5 - v[:, 2])
            p = np.stack([cx + v[:, 0] * R * persp, cy + v[:, 1] * R * persp], 1).astype(np.int32)
            front = v[:, 2] > -0.05
            col_f = CYAN if kind == "lat" else K.scale(CYAN, 0.8)
            for i in range(len(p) - 1):
                f = front[i] and front[i + 1]
                col = col_f if f else K.scale(config.ELECTRIC_BLUE, 0.35)
                cv2.line(frame, tuple(p[i]), tuple(p[i + 1]), col, thin if f else 1, cv2.LINE_AA)
                if f:
                    cv2.line(glow, tuple(p[i]), tuple(p[i + 1]), K.scale(CYAN, 0.6), max(2, int(4 * s)), cv2.LINE_AA)
        cv2.circle(glow, (int(cx), int(cy)), int(R * 0.9), K.scale(config.ELECTRIC_BLUE, 0.25), -1, cv2.LINE_AA)
        # rings + moons
        for tilt, rr, col, speed in ((0.45, 1.65, VIOLET, 0.7), (-0.25, 2.05, CYAN, -0.45)):
            rr_rot = _rot_z(self.roll) @ _rot_x(self.pitch + tilt)
            t = np.linspace(0, 2 * math.pi, 97)
            ring = np.stack([np.cos(t) * rr, np.zeros_like(t), np.sin(t) * rr], 1) @ rr_rot.T
            persp = 3.5 / (3.5 - ring[:, 2] / rr * 0.8)
            p = np.stack([cx + ring[:, 0] * R * persp, cy + ring[:, 1] * R * persp], 1).astype(np.int32)
            cv2.polylines(frame, [p], False, K.scale(col, 0.9), thin, cv2.LINE_AA)
            cv2.polylines(glow, [p], False, K.scale(col, 0.5), max(2, int(5 * s)), cv2.LINE_AA)
            a = now * speed
            moon = np.array([math.cos(a) * rr, 0, math.sin(a) * rr]) @ rr_rot.T
            mp_ = (int(cx + moon[0] * R), int(cy + moon[1] * R))
            cv2.circle(glow, mp_, int(12 * s), col, -1, cv2.LINE_AA)
            cv2.circle(frame, mp_, max(2, int(5 * s)), WHITE, -1, cv2.LINE_AA)
        # brackets + label
        b = int(R * 2.25)
        L = int(22 * s)
        x0, y0, x1, y1 = int(cx - b), int(cy - b * 0.8), int(cx + b), int(cy + b * 0.8)
        for (px, py, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            cv2.line(frame, (px, py), (px + dx * L, py), CYAN, thin, cv2.LINE_AA)
            cv2.line(frame, (px, py), (px, py + dy * L), CYAN, thin, cv2.LINE_AA)
        if T is not None:
            T(frame, "HOLO // PLANET-Q", (x0 + int(6 * s), y0 + int(8 * s)), 11, CYAN, "lt", bold=True, spacing=2)
            mode = "TWO-HAND CONTROL" if self.controlled else "RAISE BOTH HANDS TO CONTROL"
            T(frame, f"SCALE {self.radius / (120 * s):.2f}x   ROT {math.degrees(self.roll) % 360:3.0f}°   {mode}",
              (x0 + int(6 * s), y1 - int(10 * s)), 9, K.GREY, "lb", spacing=1)


# ====================================================================== time freeze
class TimeFreeze:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.until = 0.0
        self.t0 = 0.0
        self.frame = None

    def active(self, now):
        return self.frame is not None and now < self.until

    def start(self, frame, now, seconds=None):
        seconds = config.FREEZE_SECONDS if seconds is None else seconds
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        ice = cv2.merge([gray, (gray * 0.85).astype(np.uint8), (gray * 0.55).astype(np.uint8)])  # BGR: blue tint
        self.frame = cv2.addWeighted(frame, 0.25, ice, 0.75, 0)
        self.t0, self.until = now, now + seconds

    def stop(self, now):
        self.until = now

    def background(self, live, now):
        """Frozen image (with a ripple at the start) while active, else the live frame."""
        if not self.active(now):
            self.frame = None if now >= self.until else self.frame
            return live
        return self.frame

    def draw(self, frame, glow, now, T=None):
        if not self.active(now):
            return
        s = self.s
        age = now - self.t0
        left = self.until - now
        if age < 0.6:                                   # freeze ripple
            k = age / 0.6
            r = int(k * math.hypot(self.w, self.h) * 0.6)
            cv2.circle(glow, (self.w // 2, self.h // 2), r, K.scale(WHITE, 1 - k), max(4, int(18 * s)), cv2.LINE_AA)
        # frost corners
        L = int(80 * s)
        for (px, py, dx, dy) in ((0, 0, 1, 1), (self.w - 1, 0, -1, 1), (0, self.h - 1, 1, -1),
                                 (self.w - 1, self.h - 1, -1, -1)):
            cv2.line(glow, (px, py), (px + dx * L, py), CYAN, max(3, int(6 * s)), cv2.LINE_AA)
            cv2.line(glow, (px, py), (px, py + dy * L), CYAN, max(3, int(6 * s)), cv2.LINE_AA)
        if T is not None:
            blink = 0.6 + 0.4 * math.sin(now * 8)
            T(frame, "TIME FREEZE", (self.w // 2, int(self.h * 0.2)), 26, WHITE, "mm", bold=True,
              spacing=8, alpha=blink)
            T(frame, f"T-MINUS {left:0.1f} s   //   ONLY YOUR HAND MOVES", (self.w // 2, int(self.h * 0.2) + int(30 * s)),
              11, CYAN, "mm", spacing=2)


# ====================================================================== dragon fire
FIRE_COLORS = np.array([          # BGR, young -> old
    (170, 235, 255), (70, 200, 255), (30, 140, 255), (15, 85, 240),
    (10, 40, 190), (10, 20, 110), (10, 10, 40)], np.float32)


class DragonFire:
    """Kung-fu fire: show BOTH open palms, then push them towards the camera.
    One 3-second burst: ignition flash + shock rings, a swirling fire storm with
    flying sparks, then it burns out. Close your hands before the next one.
    Key X / say "QUANTIX DRAGON FIRE"."""

    CAP = 1100
    SPARKS = 320

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.hist = []                  # (t, palm1, palm2)
        self.firing = False
        self.t0 = 0.0
        self.until = 0.0
        self.last_end = -10.0
        self.rearmed = True             # hands must close between two bursts
        self.closed_since = None
        self.src = [np.array([w * 0.4, h * 0.6]), np.array([w * 0.6, h * 0.6])]
        self.count = 0
        self.rng = np.random.default_rng(21)
        self.p = np.zeros((self.CAP, 2), np.float32)
        self.v = np.zeros((self.CAP, 2), np.float32)
        self.age = np.full(self.CAP, 9.0, np.float32)
        self.life = np.ones(self.CAP, np.float32)
        self.size0 = np.ones(self.CAP, np.float32)
        self.head = 0
        self.sp = np.zeros((self.SPARKS, 2), np.float32)
        self.sv = np.zeros((self.SPARKS, 2), np.float32)
        self.sage = np.full(self.SPARKS, 9.0, np.float32)
        self.slife = np.ones(self.SPARKS, np.float32)
        self.shead = 0
        self.spin = 1.0
        self.intensity = 0.0
        self.layer = None
        self._vig = None

    # -------------------------------------------------------------- trigger
    def detect(self, gf, second, now, blocked=False):
        """Returns 'start' when the push is recognised, 'stop' when the burst ends."""
        both = (gf is not None and gf.hand_present and gf.five_open and gf.center is not None
                and second is not None and second.pts is not None and second.five_open
                and second.center is not None)
        if both:
            self.src = [np.array(gf.center[:2], float), np.array(second.center[:2], float)]
            self.hist.append((now, gf.palm, second.palm))
            self.closed_since = None
        else:
            self.hist.clear()
            self.closed_since = self.closed_since or now
        self.hist = [h for h in self.hist if now - h[0] <= config.FIRE_PUSH_WINDOW]
        if self.firing:
            if now >= self.until:
                self.firing = False
                self.last_end = now
                self.rearmed = False
                return "stop"
            return None
        if not self.rearmed and self.closed_since is not None and now - self.closed_since >= 0.25:
            self.rearmed = True
        if (both and self.rearmed and not blocked and now - self.last_end >= config.FIRE_COOLDOWN
                and len(self.hist) >= 3 and now - self.hist[0][0] >= 0.08):
            g = config.FIRE_PUSH_GROWTH
            p1 = min(h[1] for h in self.hist)
            p2 = min(h[2] for h in self.hist)
            if gf.palm >= p1 * g and second.palm >= p2 * g:
                self.start(now)
                return "start"
        return None

    def start(self, now, src=None):
        if src is not None:
            self.src = [np.array(src[0], float), np.array(src[1], float)]
        self.firing = True
        self.rearmed = False
        self.t0 = now
        self.until = now + config.FIRE_SECONDS
        self.count += 1
        self.hist.clear()
        self.spin = 1.0 if self.rng.random() < 0.5 else -1.0
        self._emit(320, burst=True)
        self._sparks(140, burst=True)

    def envelope(self, now):
        """0..1 strength over the 3 s burst: ignite, roar, burn out."""
        if not self.firing:
            return 0.0
        t = now - self.t0
        T = config.FIRE_SECONDS
        if t < 0.15:
            return t / 0.15
        if t > T - 0.7:
            return max(0.0, (T - t) / 0.7)
        return 1.0

    # -------------------------------------------------------------- particles
    def _emit(self, n, burst=False):
        if n <= 0:
            return
        s, rng = self.s, self.rng
        idx = (self.head + np.arange(n)) % self.CAP
        self.head = (self.head + n) % self.CAP
        a, b = self.src
        mid = (a + b) / 2
        k = rng.random(n)
        which = rng.choice(3, n, p=[0.4, 0.4, 0.2])      # left palm, right palm, between
        base = np.where(which[:, None] == 0, a, np.where(which[:, None] == 1, b, mid + (b - a) * (k[:, None] - 0.5) * 0.6))
        self.p[idx] = base + rng.normal(0, 10 * s, (n, 2))
        ang = rng.uniform(0, 2 * math.pi, n)
        spd = rng.uniform(380, 1350 if burst else 800, n) * s
        d = np.stack([np.cos(ang), np.sin(ang) * 0.8], 1)
        out = (base - mid)
        nrm = np.linalg.norm(out, axis=1, keepdims=True) + 1e-6
        d += 0.5 * out / nrm                             # flames spread outwards from the hands
        rad = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-6)
        d += 0.55 * self.spin * np.stack([-rad[:, 1], rad[:, 0]], 1)   # swirl: a fire vortex
        self.v[idx] = d * spd[:, None] + np.array([0, -60 * s])
        self.age[idx] = 0.0
        self.life[idx] = rng.uniform(0.45, 0.95, n)
        self.size0[idx] = rng.uniform(10, 24 if burst else 22, n) * s

    def _sparks(self, n, burst=False):
        if n <= 0:
            return
        s, rng = self.s, self.rng
        idx = (self.shead + np.arange(n)) % self.SPARKS
        self.shead = (self.shead + n) % self.SPARKS
        a, b = self.src
        base = np.where(rng.random(n)[:, None] < 0.5, a, b)
        self.sp[idx] = base + rng.normal(0, 8 * s, (n, 2))
        ang = rng.uniform(0, 2 * math.pi, n)
        spd = rng.uniform(600, 1900 if burst else 1300, n) * s
        self.sv[idx] = np.stack([np.cos(ang), np.sin(ang)], 1) * spd[:, None]
        self.sage[idx] = 0.0
        self.slife[idx] = rng.uniform(0.35, 0.9, n)

    def update(self, dt, now):
        env = self.envelope(now)
        if self.firing:
            self.intensity = min(1.0, self.intensity + dt * 8) * max(env, 0.15)
            self._emit(int(950 * dt * env))
            self._sparks(int(170 * dt * env))
        else:
            self.intensity = max(0.0, self.intensity - dt * 3)
        if not self.visible:
            return
        self.age += dt
        self.v *= np.float32(math.exp(-1.6 * dt))
        self.v[:, 1] -= 220 * self.s * dt               # hot gas rises
        self.p += self.v * dt
        self.sage += dt
        self.sv *= np.float32(math.exp(-1.2 * dt))
        self.sv[:, 1] += 500 * self.s * dt              # sparks fall
        self.sp += self.sv * dt

    @property
    def visible(self):
        return (self.firing or bool((self.age < self.life).any())
                or bool((self.sage < self.slife).any()))

    # -------------------------------------------------------------- drawing
    def _vignette(self, w, h):
        if self._vig is None or self._vig.shape[:2] != (h, w):
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
            m = np.clip((d - 0.55) / 0.8, 0, 1) ** 1.5
            self._vig = (m[..., None] * np.array([10, 70, 255], np.float32)).astype(np.uint8)
        return self._vig

    def draw(self, canvas, glow, now, T=None):
        if not self.visible:
            return canvas
        h, w = canvas.shape[:2]
        s = self.s
        q = 3                                                          # fire layer at 1/3 size
        sw, sh = w // q, h // q
        if self.layer is None or self.layer.shape[:2] != (sh, sw):
            self.layer = np.zeros((sh, sw, 3), np.uint8)
        L = self.layer
        L[:] = 0
        alive = np.nonzero(self.age < self.life)[0]
        if len(alive):
            k = self.age[alive] / self.life[alive]                     # 0 young .. 1 old
            order = np.argsort(-k)                                     # old first, young on top
            k = k[order]
            idx = alive[order]
            ci = k * (len(FIRE_COLORS) - 1)
            c0 = ci.astype(int)
            c1 = np.minimum(c0 + 1, len(FIRE_COLORS) - 1)
            t = (ci - c0)[:, None]
            cols = (FIRE_COLORS[c0] * (1 - t) + FIRE_COLORS[c1] * t) * ((1 - k) ** 1.1)[:, None]
            rs = np.maximum(1, (self.size0[idx] * (1 + 3.0 * k) / q)).astype(int)
            xs = (self.p[idx, 0] / q).astype(int)
            ys = (self.p[idx, 1] / q).astype(int)
            vel = self.v[idx]
            angs = np.degrees(np.arctan2(vel[:, 1], vel[:, 0]))
            stretch = np.minimum(2.6, 1.0 + np.linalg.norm(vel, axis=1) / (350 * s))
            for x, y, r, c, a, st in zip(xs.tolist(), ys.tolist(), rs.tolist(), cols.tolist(),
                                         angs.tolist(), stretch.tolist()):
                cv2.ellipse(L, (x, y), (int(r * st), r), a, 0, 360, c, -1)   # flame tongue along its motion
        env = self.envelope(now)
        if self.firing:                                                # white-hot cores in the palms
            pulse = 1 + 0.15 * math.sin(now * 30)
            for c in self.src:
                cc = (int(c[0] / q), int(c[1] / q))
                rr = max(2, int(30 * s * pulse * max(env, 0.3) / q))
                cv2.circle(L, cc, rr, (60, 170, 255), -1)
                cv2.circle(L, cc, max(1, rr // 2), (200, 250, 255), -1)
        L = cv2.GaussianBlur(L, (0, 0), 3.0 * s)
        big = cv2.resize(L, (w, h), interpolation=cv2.INTER_LINEAR)
        canvas = cv2.addWeighted(canvas, 1.0, big, 1.0, 0)
        cv2.addWeighted(glow, 1.0, big, 0.35, 0, dst=glow)
        # sparks: bright streaks
        alive = np.nonzero(self.sage < self.slife)[0]
        for j in alive.tolist():
            kk = float(self.sage[j] / self.slife[j])
            p1 = self.sp[j]
            p0 = p1 - self.sv[j] * 0.025
            col = (int(120 * (1 - kk)), int(230 * (1 - kk * 0.6)), 255)
            a_ = (int(p0[0]), int(p0[1]))
            b_ = (int(p1[0]), int(p1[1]))
            cv2.line(canvas, a_, b_, col, max(1, int(2 * s)), cv2.LINE_AA)
            cv2.line(glow, a_, b_, (40, 150, 255), max(2, int(5 * s)))
        # ignition: shock rings + flash
        age = now - self.t0
        if self.count and age < 0.7:
            a, b = self.src
            mid = tuple(((a + b) / 2).astype(int))
            for j, delay in enumerate((0.0, 0.15)):
                kk = (age - delay) / (0.7 - delay)
                if 0 < kk < 1:
                    r = int(60 * s + kk * 0.6 * w)
                    col = K.scale((40, 160, 255) if j == 0 else (120, 230, 255), (1 - kk) ** 1.3)
                    cv2.circle(canvas, mid, r, col, max(2, int(4 * s)), cv2.LINE_AA)
                    cv2.circle(glow, mid, r, col, max(6, int(18 * s * (1 - kk))))
            if age < 0.15:
                fa = 0.5 * (1 - age / 0.15)
                canvas = cv2.addWeighted(canvas, 1 - fa, np.full_like(canvas, (120, 220, 255)), fa, 0)
        # burning screen edges
        heat = max(self.intensity, env)
        if heat > 0.02:
            canvas = cv2.addWeighted(canvas, 1.0, self._vignette(w, h), 0.75 * heat, 0)
        if T is not None and self.firing:
            a, b = self.src
            mid = (a + b) / 2
            y = int(min(a[1], b[1]) - 175 * s)
            T(canvas, "DRAGON FLAME", (int(mid[0]), y), 20, (60, 200, 255), "mm", bold=True,
              spacing=8, alpha=max(0.2, env))
            left = max(0.0, self.until - now)
            bw = int(220 * s)
            x0 = int(mid[0] - bw / 2)
            cv2.rectangle(canvas, (x0, y + int(18 * s)), (x0 + bw, y + int(22 * s)), (20, 40, 90), -1)
            cv2.rectangle(canvas, (x0, y + int(18 * s)),
                          (x0 + int(bw * left / config.FIRE_SECONDS), y + int(22 * s)), (40, 190, 255), -1)
        return canvas
