"""
QUANTIX ULTIMATE - Stage 7
scene.py - holographic 3D objects: create, select, grab, move, rotate, zoom,
reset, spawn and delete.  Rendered with OpenCV lines (same approach as 6.2).
"""

import itertools
import math

import cv2
import numpy as np

import config

KINDS = ["cube", "sphere", "pyramid", "core"]
LABELS = {"cube": "CUBE", "sphere": "SPHERE", "pyramid": "PYRAMID", "core": "QUANTIX CORE"}


# ------------------------------------------------------------------ geometry (unit size)
def _rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def _rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def _rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def _cube():
    v = np.array(list(itertools.product([-1, 1], repeat=3)), float) * 0.72
    e = [(i, j) for i in range(8) for j in range(i + 1, 8)
         if np.sum(np.abs(v[i] - v[j]) > 0.1) == 1]
    return v, e


def _sphere(rings=8, segs=16):
    v, e = [], []
    for r in range(1, rings):
        lat = math.pi * r / rings
        for s in range(segs):
            lon = 2 * math.pi * s / segs
            v.append([math.sin(lat) * math.cos(lon), math.cos(lat),
                      math.sin(lat) * math.sin(lon)])
    for r in range(rings - 1):
        for s in range(segs):
            cur = r * segs + s
            e.append((cur, r * segs + (s + 1) % segs))
            if r < rings - 2:
                e.append((cur, cur + segs))
    return np.array(v, float) * 0.95, e


def _pyramid():
    v = np.array([[-1, 0.7, -1], [1, 0.7, -1], [1, 0.7, 1], [-1, 0.7, 1],
                  [0, -1.2, 0]], float) * 0.75          # y down = up on screen
    e = [(0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 4), (2, 4), (3, 4)]
    return v, e


def _icosahedron(radius):
    p = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, p, 0], [1, p, 0], [-1, -p, 0], [1, -p, 0],
                  [0, -1, p], [0, 1, p], [0, -1, -p], [0, 1, -p],
                  [p, 0, -1], [p, 0, 1], [-p, 0, -1], [-p, 0, 1]], float)
    v = v / np.linalg.norm(v[0]) * radius
    d = np.linalg.norm(v[0] - v[1])
    e = [(i, j) for i in range(12) for j in range(i + 1, 12)
         if abs(np.linalg.norm(v[i] - v[j]) - d) < 1e-6]
    return v, e


def _ring(radius, n=48):
    v = np.array([[math.cos(2 * math.pi * i / n) * radius, 0,
                   math.sin(2 * math.pi * i / n) * radius] for i in range(n)])
    e = [(i, (i + 1) % n) for i in range(n)]
    return v, e


GEOMETRY = {"cube": _cube(), "sphere": _sphere(), "pyramid": _pyramid()}
CORE_OUTER = _icosahedron(0.85)
CORE_INNER = _icosahedron(0.38)
CORE_RING = _ring(1.3)

DEFAULT_ROTATION = _rot_x(-0.35) @ _rot_y(0.55)


class SceneObject:
    _next_id = 1

    def __init__(self, kind, x, y, now):
        self.id = SceneObject._next_id
        SceneObject._next_id += 1
        self.kind = kind
        self.x = self.tx = float(x)
        self.y = self.ty = float(y)
        self.home = (float(x), float(y))
        self.scale = 0.01            # pops in
        self.tscale = 1.0
        self.R = DEFAULT_ROTATION.copy()
        self.spin = np.zeros(2)      # (yaw, pitch) rad/s for inertia
        self.born = now
        self.dying = None            # time delete started


class Scene:
    def __init__(self, frame_w, frame_h, bounds, now=0.0):
        self.w, self.h = frame_w, frame_h
        self.s = frame_h / 720.0
        self.bounds = bounds         # (x0, y0, x1, y1) where objects may go
        self.objects = []
        self.selected_id = None
        self.grabbed_id = None
        self.grab_offset = (0.0, 0.0)
        self.last_rotate = -1.0
        self.reset_all(now, spawn_defaults=True)

    # ------------------------------------------------------------------ helpers
    @property
    def size(self):
        return config.OBJECT_BASE_SIZE * self.s

    def get(self, oid):
        for o in self.objects:
            if o.id == oid and o.dying is None:
                return o
        return None

    @property
    def selected(self):
        return self.get(self.selected_id) if self.selected_id else None

    def _clamp(self, x, y, obj_scale=1.0):
        x0, y0, x1, y1 = self.bounds
        m = self.size * min(obj_scale, 1.4)
        return (min(max(x, x0 + m), x1 - m), min(max(y, y0 + m), y1 - m))

    def _free_spot(self):
        x0, y0, x1, y1 = self.bounds
        best, best_d = None, -1
        for gx in np.linspace(x0 + self.size * 1.5, x1 - self.size * 1.5, 6):
            for gy in np.linspace(y0 + self.size * 1.5, y1 - self.size * 1.5, 3):
                d = min([math.hypot(gx - o.tx, gy - o.ty) for o in self.objects
                         if o.dying is None] or [1e9])
                if d > best_d:
                    best, best_d = (gx, gy), d
        return best

    # ------------------------------------------------------------------ actions
    def reset_all(self, now, spawn_defaults=False):
        if spawn_defaults or not any(o.dying is None for o in self.objects):
            self.objects = []
            x0, y0, x1, y1 = self.bounds
            cy = (y0 + y1) / 2
            xs = np.linspace(x0, x1, 6)[1:5]
            for kind, x in zip(KINDS, xs):
                self.objects.append(SceneObject(kind, x, cy, now))
            self.selected_id = self.objects[3].id     # start on the QUANTIX core
        else:
            for o in self.objects:
                self.reset(o.id)
        self.grabbed_id = None

    def reset(self, oid):
        o = self.get(oid)
        if o is None:
            return False
        o.tx, o.ty = o.home
        o.tscale = 1.0
        o.R = DEFAULT_ROTATION.copy()
        o.spin[:] = 0
        return True

    def spawn(self, kind, now):
        alive = [o for o in self.objects if o.dying is None]
        if len(alive) >= config.MAX_OBJECTS:
            return None
        x, y = self._free_spot()
        o = SceneObject(kind, x, y, now)
        self.objects.append(o)
        self.selected_id = o.id
        return o

    def delete(self, oid, now):
        o = self.get(oid)
        if o is None:
            return None
        o.dying = now
        if self.selected_id == oid:
            alive = [x for x in self.objects if x.dying is None]
            self.selected_id = alive[-1].id if alive else None
        if self.grabbed_id == oid:
            self.grabbed_id = None
        return o

    def select(self, oid):
        if self.get(oid):
            self.selected_id = oid
            return True
        return False

    def select_kind(self, kind, now):
        """Select the next object of a kind; spawn one if none exists."""
        same = [o for o in self.objects if o.kind == kind and o.dying is None]
        if not same:
            return self.spawn(kind, now), True
        ids = [o.id for o in same]
        if self.selected_id in ids:
            nxt = same[(ids.index(self.selected_id) + 1) % len(same)]
        else:
            nxt = same[0]
        self.selected_id = nxt.id
        return nxt, False

    def hit_test(self, x, y):
        best, best_d = None, float("inf")
        for o in self.objects:
            if o.dying is not None:
                continue
            d = math.hypot(x - o.x, y - o.y)
            if d < self.size * o.scale * config.GRAB_RADIUS and d < best_d:
                best, best_d = o, d
        return ("obj", best.id) if best else None

    def begin_grab(self, oid, point):
        o = self.get(oid)
        if o is None:
            return False
        self.selected_id = self.grabbed_id = oid
        self.grab_offset = (o.x - point[0], o.y - point[1])
        o.spin[:] = 0
        return True

    def grab_move(self, point):
        o = self.get(self.grabbed_id) if self.grabbed_id else None
        if o is None:
            return
        o.tx, o.ty = self._clamp(point[0] + self.grab_offset[0],
                                 point[1] + self.grab_offset[1], o.tscale)

    def end_grab(self):
        o = self.get(self.grabbed_id) if self.grabbed_id else None
        if o is not None:
            o.home = (o.tx, o.ty)        # reset returns here
        self.grabbed_id = None

    def rotate(self, dx, dy, now):
        o = self.selected
        if o is None:
            return
        # the front of the object follows the fist (screen y points down, +z faces you)
        yaw = dx * config.ROTATE_GAIN
        pitch = -dy * config.ROTATE_GAIN
        o.R = _rot_y(yaw) @ _rot_x(pitch) @ o.R
        dt = now - self.last_rotate if self.last_rotate > 0 else 1 / 30
        dt = min(max(dt, 1 / 120), 0.1)
        o.spin = 0.6 * o.spin + 0.4 * np.array([yaw, pitch]) / dt
        self.last_rotate = now

    def zoom(self, amount):
        o = self.selected
        if o is None:
            return
        o.tscale = min(max(o.tscale * (1 + amount), config.SCALE_MIN), config.SCALE_MAX)

    # ------------------------------------------------------------------ update
    def update(self, dt, now):
        km = 1 - math.exp(-config.MOVE_SMOOTHING * dt)
        ks = 1 - math.exp(-config.SCALE_SMOOTHING * dt)
        keep = []
        for o in self.objects:
            if o.dying is not None:
                o.scale *= math.exp(-14 * dt)
                if now - o.dying < 0.35:
                    keep.append(o)
                continue
            o.x += (o.tx - o.x) * km
            o.y += (o.ty - o.y) * km
            o.scale += (o.tscale - o.scale) * ks
            # inertia after the fist stops rotating
            if now - self.last_rotate > 0.08 and np.any(np.abs(o.spin) > 1e-3):
                o.R = _rot_y(o.spin[0] * dt) @ _rot_x(o.spin[1] * dt) @ o.R
                o.spin *= math.exp(-config.ROTATE_INERTIA * dt)
                if np.all(np.abs(o.spin) < 0.02):
                    o.spin[:] = 0
            keep.append(o)
        self.objects = keep

    # ------------------------------------------------------------------ drawing
    def _project(self, verts, o, extra=None):
        v = verts @ (o.R if extra is None else o.R @ extra).T
        z = v[:, 2]
        persp = 3.2 / (3.2 - z)
        r = self.size * o.scale
        pts = np.stack([o.x + v[:, 0] * r * persp, o.y + v[:, 1] * r * persp], 1)
        return pts.astype(np.int32), z

    def _edges(self, frame, glow, pts, z, edges, color, width, glow_w):
        """Stage 10: edges drawn in 4 depth bands with one polylines call each
        (same look as before, far fewer OpenCV calls -> faster)."""
        if not len(edges):
            return
        e = np.asarray(edges)
        zs = (z[e[:, 0]] + z[e[:, 1]]) / 2
        zmin, zmax = z.min(), z.max()
        span = max(zmax - zmin, 1e-6)
        depth = (zs - zmin) / span                          # 0 back .. 1 front
        band = np.minimum((depth * 4).astype(int), 3)
        segs = np.stack([pts[e[:, 0]], pts[e[:, 1]]], 1).astype(np.int32)   # (n, 2, 2)
        for b in range(4):                                  # back to front
            sel = segs[band == b]
            if not len(sel):
                continue
            k = 0.35 + 0.65 * (b + 0.5) / 4
            col = tuple(int(c * k) for c in color)
            lines = list(sel)
            cv2.polylines(glow, lines, False, col, glow_w, cv2.LINE_8)    # blurred later: no AA needed
            cv2.polylines(frame, lines, False, col, width, cv2.LINE_AA)

    def draw(self, frame, glow, now, text_fn=None):
        s = self.s
        thin = max(1, int(round(2 * s)))
        thick = max(3, int(round(7 * s)))
        for o in sorted(self.objects, key=lambda q: q.id == self.selected_id):
            selected = o.id == self.selected_id and o.dying is None
            grabbed = o.id == self.grabbed_id
            color = config.VIOLET if grabbed else (config.CYAN if not selected else (255, 245, 150))

            if o.kind == "core":
                spin = _rot_y(now * 0.6)
                pts, z = self._project(CORE_OUTER[0], o, spin)
                self._edges(frame, glow, pts, z, CORE_OUTER[1], color, thin, thick)
                pts, z = self._project(CORE_INNER[0], o, _rot_y(-now * 1.4) @ _rot_x(now * 0.7))
                self._edges(frame, glow, pts, z, CORE_INNER[1], config.VIOLET, thin, thick)
                for tilt in (0.35, -0.9):
                    pts, z = self._project(CORE_RING[0], o, _rot_z(tilt) @ _rot_y(now * 0.9))
                    self._edges(frame, glow, pts, z, CORE_RING[1], config.VIOLET_SOFT, 1, thick)
                cv2.circle(glow, (int(o.x), int(o.y)), int(self.size * o.scale * 0.35),
                           config.VIOLET, -1, cv2.LINE_AA)
            else:
                verts, edges = GEOMETRY[o.kind]
                pts, z = self._project(verts, o)
                self._edges(frame, glow, pts, z, edges, color, thin, thick)
                front = z > np.percentile(z, 40)
                for p in pts[front]:
                    cv2.circle(frame, tuple(p), max(2, thin), config.WHITE, -1, cv2.LINE_AA)

            if o.dying is not None:
                continue

            r = int(self.size * o.scale * 1.45)
            cx, cy = int(o.x), int(o.y)
            if selected:
                # corner brackets
                L = int(r * 0.35)
                c = config.VIOLET if grabbed else config.GREEN
                for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    x, y = cx + sx * r, cy + sy * r
                    cv2.line(frame, (x, y), (x - sx * L, y), c, thin, cv2.LINE_AA)
                    cv2.line(frame, (x, y), (x, y - sy * L), c, thin, cv2.LINE_AA)
                # orbiting markers
                for i in range(3):
                    a = now * 1.8 + i * 2 * math.pi / 3
                    p = (int(cx + math.cos(a) * r * 0.9), int(cy + math.sin(a) * r * 0.9))
                    cv2.circle(glow, p, max(3, thick // 2), config.VIOLET, -1, cv2.LINE_AA)
                    cv2.circle(frame, p, max(2, thin), config.WHITE, -1, cv2.LINE_AA)
            if text_fn is not None:
                label = LABELS[o.kind]
                col = config.WHITE if selected else config.GREY
                text_fn(frame, label, (cx, cy + r + int(18 * s)), 15, col, anchor="mt",
                        bold=selected)
                if grabbed:
                    text_fn(frame, "GRABBED", (cx, cy - r - int(10 * s)), 12,
                            config.VIOLET, anchor="mb", bold=True)
