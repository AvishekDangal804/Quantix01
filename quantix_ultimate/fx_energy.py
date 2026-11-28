"""
QUANTIX ULTIMATE - Stage 9 "Iron Protocol"
fx_energy.py - drawing of the energy core, rings, arcs, energy field, trails,
shockwaves, pulses, the shield and the small holographic readouts.

Cheap techniques only: cached radial-glow sprites added to the image, OpenCV
lines/ellipses, and the existing bloom (glow layer) from fx.py.
"""

import math

import cv2
import numpy as np

import config
import ui_kit as K

WHITE_BLUE = (255, 240, 215)
CYAN = config.CYAN
BLUE = config.ELECTRIC_BLUE
VIOLET = config.VIOLET

_SPRITES = {}


def _sprite(radius, color, power=2.2):
    """Radial glow (uint8 BGR), cached by size bucket and colour."""
    r = max(2, int(radius) // 2 * 2)
    key = (r, color, power)
    sp = _SPRITES.get(key)
    if sp is None:
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
        d = np.sqrt(xx * xx + yy * yy) / r
        a = np.clip(1.0 - d, 0, 1) ** power
        sp = (a[..., None] * np.array(color, np.float32)).astype(np.uint8)
        if len(_SPRITES) > 160:
            _SPRITES.clear()
        _SPRITES[key] = sp
    return sp


def add_glow(img, center, radius, color, intensity=1.0, power=2.2):
    """Additively blends a soft glowing disc into img."""
    if radius < 2 or intensity <= 0.01:
        return
    sp = _sprite(radius, color, power)
    r = sp.shape[0] // 2
    cx, cy = int(center[0]), int(center[1])
    H, W = img.shape[:2]
    x0, y0, x1, y1 = cx - r, cy - r, cx + r + 1, cy + r + 1
    sx0, sy0 = max(0, -x0), max(0, -y0)
    x0c, y0c, x1c, y1c = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if x0c >= x1c or y0c >= y1c:
        return
    part = sp[sy0:sy0 + (y1c - y0c), sx0:sx0 + (x1c - x0c)]
    roi = img[y0c:y1c, x0c:x1c]
    if intensity != 1.0:
        part = cv2.convertScaleAbs(part, alpha=min(intensity, 4.0))
    cv2.add(roi, part, dst=roi)


def _ring(frame, glow, c, R, ratio, angle_deg, phase, color, s, dashes=10, k=1.0):
    """A tilted holographic ring drawn as dashed arcs."""
    axes = (max(1, int(R)), max(1, int(R * ratio)))
    step = 360 / dashes
    col = K.scale(color, k)
    for i in range(dashes):
        a0 = i * step + math.degrees(phase)
        cv2.ellipse(frame, c, axes, angle_deg, a0, a0 + step * 0.62, col, max(1, int(1.5 * s)), cv2.LINE_AA)
        cv2.ellipse(glow, c, axes, angle_deg, a0, a0 + step * 0.62, col, max(3, int(6 * s)), cv2.LINE_AA)


def _bolt(rng, p0, p1, segs=7, jag=0.22):
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0
    n = np.array([-d[1], d[0]]) / (np.linalg.norm(d) + 1e-6)
    pts = [p0]
    for i in range(1, segs):
        t = i / segs
        off = rng.normal(0, jag) * np.linalg.norm(d) * math.sin(math.pi * t)
        pts.append(p0 + d * t + n * off)
    pts.append(p1)
    return np.array(pts, np.int32)


class EnergyRenderer:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.rng = np.random.default_rng(5)
        self.bolts = []
        self.bolt_t = -1.0
        n = 28
        self.p_ang = self.rng.uniform(0, 2 * math.pi, n)
        self.p_rad = self.rng.uniform(1.3, 2.3, n)
        self.p_spd = self.rng.uniform(0.8, 2.2, n) * self.rng.choice([-1, 1], n)
        self.p_tilt = self.rng.uniform(0.25, 0.9, n)
        self._hex = {}

    # ------------------------------------------------------------------ core
    def draw(self, frame, glow, en, now, T=None, show_labels=True):
        if not (np.all(np.isfinite(en.pos)) and np.isfinite(en.palm) and 0 < en.palm < 4 * self.h):
            return                                   # safety: skip a frame with invalid values
        if en.shield_on and en.shield_center is not None:
            self._shield(frame, glow, en, now, T, show_labels)
        for x, y, t0, power in en.shockwaves:
            self._shockwave(frame, glow, (x, y), now - t0, power, en.palm)
        for x, y, t0, power in en.pulses:
            self._pulse(frame, glow, (x, y), now - t0, power, en.palm)
        if en.free_charge > 0.02 and en.free_pos is not None and not en.core_visible:
            r = en.palm * (0.12 + 0.25 * en.free_charge)
            add_glow(glow, en.free_pos, r * 3, CYAN, 0.7 + en.free_charge)
            add_glow(frame, en.free_pos, r, WHITE_BLUE, 1.0)
            if T is not None and show_labels:
                T(frame, f"CHARGE {int(en.free_charge * 100):03d}%", (en.free_pos[0] + r * 2, en.free_pos[1]),
                  10, CYAN, "lm", bold=True)
        if not en.core_visible:
            return
        if en.state == "LAUNCHED" or (en.state == "VANISH" and en.launch is not None):
            self._launched(frame, glow, en, now)
            return
        self._core(frame, glow, en, now, T, show_labels)

    def _core(self, frame, glow, en, now, T, show_labels):
        s = self.s
        sc = max(0.0, en.scale)
        fade = 1.0
        if en.state == "DISSIPATE":
            fade = max(0.0, 1 - (now - en.t_state) / 0.6)
        if en.state == "VANISH":
            fade = max(0.0, 1 - (now - en.t_state) / 0.45)
        R = config.CORE_RADIUS * en.palm * sc
        if R < 2:
            return
        c = (int(en.pos[0]), int(en.pos[1]))
        ch = en.charge
        inten = (0.75 + 0.9 * ch) * fade
        pulse = 1 + 0.06 * math.sin(now * (6 + 10 * ch))

        # energy field under the core (between core and palm)
        fy = int(c[1] + R * 2.3)                     # just below the core
        fc = (c[0], fy)
        FR = R * 2.1
        for i, (rr, col) in enumerate([(1.0, CYAN), (0.72, BLUE), (1.25, VIOLET)]):
            _ring(frame, glow, fc, FR * rr, 0.28, 0, now * (1.2 - 0.5 * i) * (1 if i % 2 == 0 else -1),
                  col, s, dashes=14 - 3 * i, k=0.8 * fade)
        add_glow(glow, fc, FR * 1.1, BLUE, 0.35 * fade, power=3.0)
        # light beam from field to core
        cv2.line(glow, fc, c, K.scale(CYAN, 0.5 * fade), max(2, int(R * 0.5)), cv2.LINE_AA)

        # summon: particles spiral in
        if en.state == "SUMMONING":
            k = min(1.0, (now - en.t_state) / config.SUMMON_SECONDS)
            for i in range(24):
                a = i * 0.26 + now * 4
                rr = R * (5.0 * (1 - k) + 1.0)
                p = (int(c[0] + math.cos(a) * rr), int(c[1] + math.sin(a) * rr * 0.7))
                cv2.circle(frame, p, max(1, int(2 * s)), WHITE_BLUE, -1, cv2.LINE_AA)
                cv2.circle(glow, p, max(3, int(6 * s)), CYAN, -1, cv2.LINE_AA)

        # outer halo and body
        add_glow(glow, c, R * 3.2 * pulse, BLUE, 0.55 * inten, power=2.5)
        add_glow(glow, c, R * 2.0 * pulse, CYAN, 0.8 * inten)
        add_glow(frame, c, R * 1.15, CYAN, 0.55 * inten, power=1.4)
        add_glow(frame, c, R * 0.95, WHITE_BLUE, 1.0 * inten, power=1.1)

        # procedural pattern inside: rotating latitude lines and a swirl
        for i in range(4):
            ph = now * (1.3 + 0.4 * i) + i * 0.8
            ax = (max(1, int(R * 0.82)), max(1, int(R * 0.82 * abs(math.cos(ph)))))
            cv2.ellipse(frame, c, ax, (i * 45 + now * 20) % 180, 0, 360,
                        K.scale((255, 255, 255), 0.35 * fade), 1, cv2.LINE_AA)
        sw = []
        for j in range(26):
            a = j * 0.45 + now * 3.2
            rr = R * 0.75 * (j / 26)
            sw.append((c[0] + math.cos(a) * rr, c[1] + math.sin(a) * rr))
        cv2.polylines(frame, [np.array(sw, np.int32)], False, K.scale(VIOLET, 0.9 * fade), 1, cv2.LINE_AA)

        # rings (hand roll tilts them, orbit spins them)
        tilt = math.degrees(en.ring_tilt)
        for i, (rr, ratio, col) in enumerate([(1.6, 0.34, CYAN), (2.0, 0.55, VIOLET), (2.45, 0.22, BLUE)]):
            _ring(frame, glow, c, R * rr * pulse, ratio, (tilt + 35 * i) % 180, en.ring_angle[i], col, s,
                  dashes=8 + 2 * i, k=fade)

        # electric arcs, regenerated ~16 times a second
        if now - self.bolt_t > 0.06:
            self.bolt_t = now
            self.bolts = []
            n = 2 + int(4 * ch)
            for _ in range(n):
                a = self.rng.uniform(0, 2 * math.pi)
                p0 = (math.cos(a) * R * 0.9, math.sin(a) * R * 0.9)
                L = self.rng.uniform(1.5, 2.4 + ch)
                p1 = (math.cos(a + self.rng.normal(0, 0.3)) * R * L, math.sin(a + self.rng.normal(0, 0.3)) * R * L)
                self.bolts.append(_bolt(self.rng, p0, p1))
        for b in self.bolts:
            pts = b + np.array(c, np.int32)
            cv2.polylines(glow, [pts], False, K.scale(VIOLET, fade), max(2, int(4 * s)), cv2.LINE_AA)
            cv2.polylines(frame, [pts], False, K.scale(WHITE_BLUE, fade), 1, cv2.LINE_AA)

        # orbiting particles with short light trails
        self.p_ang += self.p_spd * (1 + ch) * 0.033
        for a, rad, tl, sp in zip(self.p_ang, self.p_rad, self.p_tilt, self.p_spd):
            p = (int(c[0] + math.cos(a) * R * rad), int(c[1] + math.sin(a) * R * rad * tl))
            q = (int(c[0] + math.cos(a - 0.25 * np.sign(sp)) * R * rad), int(c[1] + math.sin(a - 0.25 * np.sign(sp)) * R * rad * tl))
            cv2.line(glow, q, p, K.scale(CYAN, 0.7 * fade), max(2, int(3 * s)), cv2.LINE_AA)
            cv2.circle(frame, p, max(1, int(1.6 * s)), K.scale(WHITE_BLUE, fade), -1, cv2.LINE_AA)

        # holographic readout
        if T is not None and show_labels and fade > 0.3:
            lx, ly = int(c[0] + R * 2.7), int(c[1] - R * 1.4)
            lx = min(lx, self.w - int(150 * s))
            cv2.line(frame, (int(c[0] + R * 1.2), int(c[1] - R * 0.7)), (lx - 4, ly + int(8 * s)),
                     K.scale(CYAN, 0.6), 1, cv2.LINE_AA)
            state = {"SUMMONING": "MATERIALISING", "HOVER": "STABLE"}.get(en.state, en.state)
            T(frame, "Q-CORE // " + state, (lx, ly), 10, CYAN, "lt", bold=True, spacing=1.2)
            T(frame, f"CHARGE {int(ch * 100):03d}%", (lx, ly + int(15 * s)), 10, (255, 255, 255), "lt", bold=True)
            bw = int(110 * s)
            y = ly + int(31 * s)
            cv2.rectangle(frame, (lx, y), (lx + bw, y + max(2, int(3 * s))), K.EDGE, -1)
            cv2.rectangle(frame, (lx, y), (lx + int(bw * ch), y + max(2, int(3 * s))), VIOLET if ch >= 1 else CYAN, -1)
            T(frame, f"RING {en.readout()['ring']:.1f} RAD/S", (lx, y + int(8 * s)), 9, K.GREY, "lt")

    # ------------------------------------------------------------------ launched / effects
    def _launched(self, frame, glow, en, now):
        s = self.s
        fade = 1.0 if en.state == "LAUNCHED" else max(0.0, 1 - (now - en.t_state) / 0.45)
        R = config.CORE_RADIUS * en.palm * max(en.scale, 0.0)
        tr = list(en.trail)
        for i in range(1, len(tr)):
            k = i / len(tr)
            p0 = (int(tr[i - 1][0]), int(tr[i - 1][1]))
            p1 = (int(tr[i][0]), int(tr[i][1]))
            wdt = max(1, int(R * 1.4 * k))
            cv2.line(glow, p0, p1, K.scale(CYAN, k * fade), wdt * 2, cv2.LINE_AA)
            cv2.line(frame, p0, p1, K.scale(CYAN, k * fade * 0.9), max(1, wdt // 6), cv2.LINE_AA)
        if R < 1.5:
            return
        # motion blur: ghosts along the velocity
        v = en.vel
        sp = np.linalg.norm(v)
        d = v / sp if sp > 1e-3 else np.zeros(2)
        for g in range(4, 0, -1):
            p = en.pos - d * R * 0.9 * g
            add_glow(frame, p, R * (1 - 0.12 * g), CYAN, 0.35 * fade)
        add_glow(glow, en.pos, R * 3.0, BLUE, 0.8 * fade)
        add_glow(frame, en.pos, R, WHITE_BLUE, 1.2 * fade, power=1.1)
        if en.state == "VANISH":                       # cinematic disappearance: flare + rays
            k = (now - en.t_state) / 0.45
            c = (int(np.clip(en.pos[0], 0, self.w - 1)), int(np.clip(en.pos[1], 0, self.h - 1)))
            add_glow(glow, c, en.palm * (1 + 3 * k), CYAN, 1.2 * (1 - k))
            for i in range(10):
                a = i * math.pi / 5 + k
                p = (int(c[0] + math.cos(a) * en.palm * 2.5 * k), int(c[1] + math.sin(a) * en.palm * 2.5 * k))
                cv2.line(glow, c, p, K.scale(VIOLET, 1 - k), max(2, int(3 * s)), cv2.LINE_AA)

    def _shockwave(self, frame, glow, c, age, power, palm):
        k = age / 0.7
        if k >= 1:
            return
        e = 1 - (1 - k) ** 3
        c = (int(c[0]), int(c[1]))
        for i, col in enumerate((WHITE_BLUE, CYAN, VIOLET)):
            r = int(palm * (0.5 + (2.4 + 1.4 * power) * e) * (1 - 0.12 * i))
            cv2.circle(frame, c, r, K.scale(col, 1 - k), max(1, int(2 * self.s)), cv2.LINE_AA)
            cv2.circle(glow, c, r, K.scale(col, 1 - k), max(4, int(14 * self.s * (1 - k))), cv2.LINE_AA)
        if k < 0.25:
            add_glow(glow, c, palm * 2.2, WHITE_BLUE, (0.25 - k) * 4)

    def _pulse(self, frame, glow, c, age, power, palm):
        k = age / 1.0
        if k >= 1:
            return
        e = 1 - (1 - k) ** 2
        c = (int(c[0]), int(c[1]))
        R = int(palm * (1 + 7 * power) * e)
        for j in range(3):
            rr = int(R * (1 - 0.15 * j))
            cv2.circle(glow, c, max(1, rr), K.scale(CYAN if j != 1 else VIOLET, (1 - k)), max(3, int(10 * self.s)), cv2.LINE_AA)
            cv2.circle(frame, c, max(1, rr), K.scale(WHITE_BLUE, (1 - k) * 0.8), 1, cv2.LINE_AA)
        for i in range(24):
            a = i * math.pi / 12
            p = (int(c[0] + math.cos(a) * R * 0.9), int(c[1] + math.sin(a) * R * 0.9))
            q = (int(c[0] + math.cos(a) * R * 0.75), int(c[1] + math.sin(a) * R * 0.75))
            cv2.line(glow, q, p, K.scale(CYAN, 1 - k), max(2, int(4 * self.s)), cv2.LINE_AA)

    # ------------------------------------------------------------------ shield
    def _hex_mask(self, R):
        """(lattice mask, disc mask) for a shield of radius R, cached."""
        r = max(8, int(R) // 8 * 8)
        m = self._hex.get(r)
        if m is None:
            size = 2 * r + 1
            m = np.zeros((size, size), np.uint8)
            cell = max(10, int(26 * self.s))
            h = cell * math.sqrt(3) / 2
            row = 0
            y = -h
            while y < size + h:
                off = cell * 0.75 if row % 2 else 0
                x = -cell + off
                while x < size + cell:
                    pts = np.array([(x + cell / 2 * math.cos(a), y + cell / 2 * math.sin(a))
                                    for a in np.arange(6) * math.pi / 3], np.int32)
                    cv2.polylines(m, [pts], True, 255, 1, cv2.LINE_AA)
                    x += cell * 1.5
                y += h / 2 * 1.0 + h / 2
                row += 1
            yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
            d = np.sqrt(xx * xx + yy * yy) / r
            m = (m.astype(np.float32) * np.clip(1.15 - d, 0, 1) * (d <= 1)).astype(np.uint8)
            disc = (d <= 1).astype(np.uint8)
            if len(self._hex) > 40:
                self._hex.clear()
            self._hex[r] = (m, disc)
            m = (m, disc)
        return m

    def _shield(self, frame, glow, en, now, T, show_labels):
        s = self.s
        c = (int(en.shield_center[0]), int(en.shield_center[1]))
        R = int(en.shield_r)
        if R < 10:
            return
        grow = min(1.0, (now - en.shield_t0) / 0.35)
        R = int(R * (0.6 + 0.4 * (1 - (1 - grow) ** 3)))
        R = max(8, R // 8 * 8)                      # size buckets so masks are cached
        H, W = frame.shape[:2]
        m, disc = self._hex_mask(R)
        r2 = m.shape[0] // 2
        x0, y0, x1, y1 = max(c[0] - r2, 0), max(c[1] - r2, 0), min(c[0] + r2 + 1, W), min(c[1] + r2 + 1, H)
        if x1 > x0 and y1 > y0:
            roi = frame[y0:y1, x0:x1]
            mx0, my0 = x0 - (c[0] - r2), y0 - (c[1] - r2)
            sub = m[my0:my0 + (y1 - y0), mx0:mx0 + (x1 - x0)]
            dsub = disc[my0:my0 + (y1 - y0), mx0:mx0 + (x1 - x0)]
            # translucent tint inside the disc
            tint = np.empty_like(roi)
            tint[:] = (90, 45, 10)
            blend = cv2.addWeighted(roi, 0.82, tint, 0.18, 0)
            cv2.copyTo(blend, dsub, roi)
            if sub.shape[:2] == roi.shape[:2]:
                shimmer = 0.45 + 0.25 * math.sin(now * 3)
                col = cv2.merge([(sub * (c_ / 255.0) * shimmer).astype(np.uint8) for c_ in CYAN])
                cv2.add(roi, col, dst=roi)
                g = glow[y0:y1, x0:x1]
                cv2.add(g, (col * 0.6).astype(np.uint8), dst=g)
        # rim and ripples
        cv2.circle(frame, c, R, WHITE_BLUE, max(1, int(2 * s)), cv2.LINE_AA)
        cv2.circle(glow, c, R, CYAN, max(4, int(12 * s)), cv2.LINE_AA)
        for j in range(2):
            k = ((now * 0.8 + j * 0.5) % 1.0)
            cv2.circle(glow, c, int(R * k), K.scale(BLUE, 1 - k), max(2, int(4 * s)), cv2.LINE_AA)
        for i in range(6):
            a0 = math.degrees(now * 0.9) + i * 60
            cv2.ellipse(frame, c, (R + int(10 * s), R + int(10 * s)), 0, a0, a0 + 34, VIOLET,
                        max(1, int(2 * s)), cv2.LINE_AA)
        if T is not None and show_labels:
            T(frame, "AEGIS FIELD // ACTIVE", (c[0], c[1] - R - int(22 * s)), 10, CYAN, "mm", bold=True, spacing=1.5)
            T(frame, f"RADIUS {R} PX", (c[0], c[1] - R - int(9 * s)), 9, K.GREY, "mm")
