"""
QUANTIX ULTIMATE - Stage 11 LAB
physics.py - gravity / zero-g physics for the 3D objects.

    Key Y or "QUANTIX GRAVITY"      cycle  OFF -> GRAVITY -> ZERO-G -> OFF
    PINCH an object, move, let go   throw it (it keeps your hand's speed)
    Objects bounce off the workspace walls and each other, spin when they roll,
    throw sparks on hard hits, and are pushed by the repulsor blast, dragon flame,
    energy pulses and the energy-core shockwaves.

Simple circle physics (impulses + positional correction), a few sub-steps per frame,
so it stays stable when the camera is slow.
"""

import math
from collections import deque

import numpy as np

import config

MODES = ["OFF", "GRAVITY", "ZERO-G"]


class Body:
    __slots__ = ("vx", "vy", "hist")

    def __init__(self):
        self.vx = self.vy = 0.0
        self.hist = deque(maxlen=10)         # (t, x, y) while grabbed -> throw speed


class PhysicsWorld:
    def __init__(self, scene, s):
        self.scene = scene
        self.s = s
        self.mode = "OFF"
        self.bodies = {}
        self.impacts = []                    # (x, y, strength) since the last read
        self.stats = {"bounces": 0, "throws": 0}

    @property
    def on(self):
        return self.mode != "OFF"

    def cycle(self):
        self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
        if not self.on:
            for o in self.scene.objects:      # objects stay where they landed
                o.tx, o.ty = o.x, o.y
                o.home = (o.x, o.y)
        else:
            for o in self.scene.objects:
                b = self._body(o)
                if self.mode == "ZERO-G":
                    rng = np.random.default_rng(o.id)
                    b.vx, b.vy = rng.normal(0, 60 * self.s, 2)
        return self.mode

    def set_mode(self, mode):
        while self.mode != mode:
            self.cycle()
        return self.mode

    def _body(self, o):
        b = self.bodies.get(o.id)
        if b is None:
            b = self.bodies[o.id] = Body()
        return b

    def radius(self, o):
        return self.scene.size * o.scale * 0.95

    # -------------------------------------------------------------- forces
    def impulse(self, x, y, strength, reach):
        """Push every object away from (x, y). strength in px/s at the centre."""
        if not self.on:
            return
        for o in self.scene.objects:
            if o.dying is not None or o.id == self.scene.grabbed_id:
                continue
            dx, dy = o.x - x, o.y - y
            d = math.hypot(dx, dy) or 1.0
            if d < reach:
                k = strength * (1 - d / reach)
                b = self._body(o)
                b.vx += dx / d * k
                b.vy += dy / d * k
                o.spin += np.array([dx / d, dy / d]) * k * 0.01

    # -------------------------------------------------------------- step
    def update(self, dt, now):
        sc = self.scene
        alive = [o for o in sc.objects if o.dying is None]
        for oid in list(self.bodies):
            if not any(o.id == oid for o in alive):
                del self.bodies[oid]
        if not self.on:
            return
        x0, y0, x1, y1 = sc.bounds
        g = config.PHYS_GRAVITY * self.s if self.mode == "GRAVITY" else 0.0
        drag = config.PHYS_AIR_DRAG if self.mode == "GRAVITY" else config.PHYS_ZEROG_DRAG
        e = config.PHYS_RESTITUTION
        n = max(1, int(math.ceil(dt / (1 / 120))))
        h = dt / n
        grabbed = sc.grabbed_id
        # grabbed object: remember its motion for the throw
        for o in alive:
            b = self._body(o)
            if o.id == grabbed:
                b.hist.append((now, o.x, o.y))
            elif b.hist:                               # just released -> throw
                pts = [p for p in b.hist if now - p[0] <= 0.25]
                if len(pts) >= 2 and pts[-1][0] > pts[0][0]:
                    t = pts[-1][0] - pts[0][0]
                    b.vx = (pts[-1][1] - pts[0][1]) / t * config.PHYS_THROW_GAIN
                    b.vy = (pts[-1][2] - pts[0][2]) / t * config.PHYS_THROW_GAIN
                    if math.hypot(b.vx, b.vy) > 300 * self.s:
                        self.stats["throws"] += 1
                b.hist.clear()
        free = [o for o in alive if o.id != grabbed]
        for _ in range(n):
            for o in free:
                b = self._body(o)
                b.vy += g * h
                k = math.exp(-drag * h)
                b.vx *= k
                b.vy *= k
                o.x += b.vx * h
                o.y += b.vy * h
                r = self.radius(o)
                # walls
                for axis, lo, hi in (("x", x0 + r, x1 - r), ("y", y0 + r, y1 - r)):
                    p = getattr(o, axis)
                    v = b.vx if axis == "x" else b.vy
                    hit = None
                    if p < lo:
                        p, hit = lo, abs(v)
                        v = abs(v) * e
                    elif p > hi:
                        p, hit = hi, abs(v)
                        v = -abs(v) * e
                    if hit is not None:
                        setattr(o, axis, p)
                        if axis == "x":
                            b.vx = v
                        else:
                            b.vy = v
                            b.vx *= config.PHYS_FLOOR_FRICTION if p == hi and g > 0 else 1.0
                        self._impact(o.x, o.y, hit)
            # object vs object (including the grabbed one, which acts as a heavy bat)
            for i in range(len(alive)):
                a = alive[i]
                for j in range(i + 1, len(alive)):
                    c = alive[j]
                    self._collide(a, c, grabbed, e)
        for o in free:                                 # keep the old smoothing out of the way
            o.tx, o.ty = o.x, o.y
            b = self._body(o)
            # rolling / tumbling spin from the motion
            o.spin[0] += (b.vx / max(self.radius(o), 1.0) * 0.6 - o.spin[0]) * min(1.0, dt * 3)
            o.spin[1] += (-b.vy / max(self.radius(o), 1.0) * 0.3 - o.spin[1]) * min(1.0, dt * 3)

    def _collide(self, a, c, grabbed, e):
        ra, rc = self.radius(a), self.radius(c)
        dx, dy = c.x - a.x, c.y - a.y
        d = math.hypot(dx, dy)
        if d >= ra + rc or d < 1e-6:
            return
        nx, ny = dx / d, dy / d
        ba, bc = self._body(a), self._body(c)
        ma = 1e9 if a.id == grabbed else a.scale ** 2
        mc = 1e9 if c.id == grabbed else c.scale ** 2
        if a.id == grabbed:                            # the hand moves the grabbed one
            ba.vx, ba.vy = self._grab_speed(ba)
        if c.id == grabbed:
            bc.vx, bc.vy = self._grab_speed(bc)
        inv = 1 / ma + 1 / mc
        overlap = ra + rc - d
        if a.id != grabbed:
            a.x -= nx * overlap * (1 / ma) / inv
            a.y -= ny * overlap * (1 / ma) / inv
        if c.id != grabbed:
            c.x += nx * overlap * (1 / mc) / inv
            c.y += ny * overlap * (1 / mc) / inv
        rv = (bc.vx - ba.vx) * nx + (bc.vy - ba.vy) * ny
        if rv > 0:
            return
        j = -(1 + e) * rv / inv
        if a.id != grabbed:
            ba.vx -= j * nx / ma
            ba.vy -= j * ny / ma
        if c.id != grabbed:
            bc.vx += j * nx / mc
            bc.vy += j * ny / mc
        self._impact(a.x + nx * ra, a.y + ny * ra, abs(rv))

    @staticmethod
    def _grab_speed(b):
        if len(b.hist) >= 2 and b.hist[-1][0] > b.hist[0][0]:
            t = b.hist[-1][0] - b.hist[0][0]
            return (b.hist[-1][1] - b.hist[0][1]) / t, (b.hist[-1][2] - b.hist[0][2]) / t
        return 0.0, 0.0

    def _impact(self, x, y, speed):
        if speed > config.PHYS_IMPACT_SPEED * self.s:
            self.impacts.append((x, y, speed))
            self.stats["bounces"] += 1

    def take_impacts(self):
        out, self.impacts = self.impacts, []
        return out
