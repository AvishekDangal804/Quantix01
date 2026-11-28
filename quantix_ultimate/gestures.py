"""
QUANTIX ULTIMATE - Stage 7
gestures.py - landmark smoothing, finger geometry and the gesture state machine.

Beginner gesture set
--------------------
  OPEN hand ............ idle (nothing moves).  Fast sideways move = SWIPE panel.
  POINT (index only) ... cursor.  Hold still on a button/object = SELECT (dwell).
  PINCH (thumb+index) .. GRAB the object under the pinch and move it.
  FIST ................. ROTATE the selected object by moving the fist.
  V-SIGN (index+middle)  ZOOM the selected object: move up = bigger, down = smaller.

States: IDLE, HOVER, SELECT, GRAB, ROTATE, ZOOM.
Nothing moves unless the hand is clearly in GRAB, ROTATE or ZOOM.
"""

import math
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

import config

# ------------------------------------------------------------------ constants
WRIST = 0
THUMB_TIP = 4
INDEX_MCP, INDEX_TIP = 5, 8
MIDDLE_MCP = 9
PINKY_MCP = 17
PALM_POINTS = [0, 5, 9, 13, 17]
FINGERS = {                       # MCP, PIP, DIP, TIP
    "index": (5, 6, 7, 8),
    "middle": (9, 10, 11, 12),
    "ring": (13, 14, 15, 16),
    "pinky": (17, 18, 19, 20),
}

# poses
NONE, RELAXED, OPEN, POINT, PINCH, FIST, VSIGN = (
    "NONE", "RELAXED", "OPEN", "POINT", "PINCH", "FIST", "V-SIGN")
# states
IDLE, HOVER, SELECT, GRAB, ROTATE, ZOOM = (
    "IDLE", "HOVER", "SELECT", "GRAB", "ROTATE", "ZOOM")

# Target kinds returned by hit_test (Stage 8 adds "drag" and "canvas"):
#   ("ui", id[, dwell])  button / key: dwell or pinch-click activates it
#   ("obj", id)          3D object: dwell selects, pinch grabs
#   ("drag", id)         window title bar: pinch drags the window
#   ("canvas", id)       drawing area: pinch draws
SELECTABLE_KINDS = ("ui", "obj")
GRAB_KINDS = ("obj", "drag", "canvas")


def _selectable(target):
    return target is not None and target[0] in SELECTABLE_KINDS and target[1] is not None


def _dwell_time(target):
    """A target may carry its own dwell time as a third item (e.g. keyboard keys)."""
    if target is not None and len(target) > 2 and target[2]:
        return float(target[2])
    return config.DWELL_TIME


# ------------------------------------------------------------------ One Euro filter
class OneEuroFilter:
    """Low-latency smoothing (Casiez et al. 2012), vectorised for numpy arrays.

    Smooths strongly when the hand is still, reacts fast when it moves.
    """

    def __init__(self, min_cutoff=None, beta=None, d_cutoff=None):
        self.min_cutoff = config.FILTER_MIN_CUTOFF if min_cutoff is None else min_cutoff
        self.beta = config.FILTER_BETA if beta is None else beta
        self.d_cutoff = config.FILTER_D_CUTOFF if d_cutoff is None else d_cutoff
        self.x_prev = None
        self.dx_prev = None
        self.t_prev = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def reset(self):
        self.x_prev = self.dx_prev = self.t_prev = None

    def __call__(self, x, t):
        x = np.asarray(x, dtype=np.float64)
        if self.x_prev is None:
            self.x_prev = x.copy()
            self.dx_prev = np.zeros_like(x)
            self.t_prev = t
            return x.copy()
        dt = max(t - self.t_prev, 1e-3)
        dx = (x - self.x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1 - a_d) * self.dx_prev
        speed = np.abs(dx_hat)
        if x.ndim == 2:                           # one speed per landmark
            speed = np.linalg.norm(dx_hat, axis=1, keepdims=True)
        cutoff = self.min_cutoff + self.beta * speed
        a = 1.0 / (1.0 + (1.0 / (2.0 * math.pi * cutoff)) / dt)
        x_hat = a * x + (1 - a) * self.x_prev
        self.x_prev, self.dx_prev, self.t_prev = x_hat, dx_hat, t
        return x_hat


# ------------------------------------------------------------------ geometry
def _angle(a, b, c):
    """Bend at b in degrees: 0 = straight line a-b-c."""
    v1 = b - a
    v2 = c - b
    n1 = np.linalg.norm(v1)
    n2 = np.linalg.norm(v2)
    if n1 < 1e-6 or n2 < 1e-6:
        return 0.0
    cos = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
    return math.degrees(math.acos(cos))


def finger_bend(pts, finger):
    """Total bend at PIP + DIP joints. Independent of hand rotation."""
    mcp, pip, dip, tip = FINGERS[finger]
    return _angle(pts[mcp], pts[pip], pts[dip]) + _angle(pts[pip], pts[dip], pts[tip])


def palm_size(pts):
    """Wrist-to-middle-knuckle length, protected against foreshortening."""
    length = np.linalg.norm(pts[MIDDLE_MCP] - pts[WRIST])
    width = np.linalg.norm(pts[PINKY_MCP] - pts[INDEX_MCP]) * 1.3
    return max(length, width, 1.0)


def palm_center(pts):
    return pts[PALM_POINTS].mean(axis=0)


def thumb_extended(pts, palm):
    """Stage 9: thumb is out (not folded across the palm).
    Straight thumb (small bends at MCP and IP) and tip far from the pinky knuckle
    (a thumb folded across the palm ends up near the pinky side)."""
    bend = _angle(pts[1], pts[2], pts[3]) + _angle(pts[2], pts[3], pts[4])
    reach = np.linalg.norm(pts[THUMB_TIP][:2] - pts[PINKY_MCP][:2]) / max(palm, 1.0)
    return bend < config.THUMB_MAX_BEND and reach > config.THUMB_MIN_REACH


@dataclass
class HandFeatures:
    pts: np.ndarray                 # (21, 3) pixels
    palm: float
    center: np.ndarray              # (3,)
    pinch_ratio: float
    reach: float                    # index tip distance from palm centre / palm
    bends: dict
    fingers: dict                   # finger -> "ext" | "curl"


class FingerStates:
    """Extended / curled per finger, with hysteresis so states don't flicker."""

    def __init__(self):
        self.state = {f: "curl" for f in FINGERS}

    def update(self, bends):
        for f, bend in bends.items():
            if bend < config.FINGER_EXTENDED_BELOW:
                self.state[f] = "ext"
            elif bend > config.FINGER_CURLED_ABOVE:
                self.state[f] = "curl"
            # in between: keep the previous state (hysteresis band)
        return dict(self.state)


def classify_pose(f: HandFeatures, currently_pinching: bool):
    ext = f.fingers
    limit = config.PINCH_OFF if currently_pinching else config.PINCH_ON
    if f.pinch_ratio < limit and f.reach >= config.PINCH_MIN_REACH:
        return PINCH
    curled = sum(1 for s in ext.values() if s == "curl")
    if curled == 4:
        return FIST
    if (ext["index"] == "ext" and ext["middle"] == "ext"
            and ext["ring"] == "curl" and ext["pinky"] == "curl"):
        return VSIGN
    if (ext["index"] == "ext" and ext["middle"] == "curl"
            and ext["ring"] == "curl" and ext["pinky"] == "curl"):
        return POINT
    if 4 - curled >= 3:
        return OPEN
    return RELAXED


# ------------------------------------------------------------------ output
@dataclass
class GestureFrame:
    hand_present: bool = False
    tracking: str = "SEARCHING"      # LOCKED / HOLD / SEARCHING
    pose: str = NONE
    state: str = IDLE
    cursor: tuple = None             # (x, y) pixels when pointing / grabbing
    pts: np.ndarray = None           # filtered landmarks in pixels
    palm: float = 0.0
    dwell_target: tuple = None
    dwell_progress: float = 0.0
    hover_target: tuple = None       # what the pointing finger is over
    fingers: dict = None             # Stage 9: finger -> "ext" | "curl"
    thumb_ext: bool = False          # Stage 9: thumb extended
    five_open: bool = False          # Stage 9: all five fingers extended (open palm)
    center: tuple = None             # Stage 9: palm centre in pixels
    grab_target: tuple = None
    events: list = field(default_factory=list)


# ------------------------------------------------------------------ engine
class GestureEngine:
    """Turns hand landmarks into states and events.

    hit_test(x, y) -> target or None.  A target is a tuple like
    ("ui", "btn_id") or ("obj", 3).  ("ui", None) blocks the area
    (panel background) without being selectable.
    """

    def __init__(self, frame_w, frame_h):
        self.w, self.h = frame_w, frame_h
        self.filter = OneEuroFilter()
        self.fingers = FingerStates()
        self.stable_pose = NONE
        self.candidate = NONE
        self.candidate_frames = 0
        self.state = IDLE
        self.last_seen = None
        self.prev_center = None
        self.grab_target = None
        self.dwell_target = None
        self.dwell_start = 0.0
        self.dwell_last_on = 0.0
        self.dwell_done = False
        self.swipe_hist = deque()
        self.last_swipe = -10.0
        self.hover_target = None         # last UI target pointed at (for pinch-click)
        self.hover_time = -10.0
        self.hover_point = (0.0, 0.0)
        self.consumed = None             # target already activated; must be left first
        self.consumed_src = None
        self.last_cursor = None
        self.last_pts = None
        self.last_palm = 0.0

    def resize(self, w, h):
        self.w, self.h = w, h

    # -------------------------------------------------------------- helpers
    def _features(self, norm_landmarks, t):
        px = np.asarray(norm_landmarks, dtype=np.float64).copy()
        px[:, 0] *= self.w
        px[:, 1] *= self.h
        px[:, 2] *= self.w                      # MediaPipe z uses x scale
        pts = self.filter(px, t)
        palm = palm_size(pts)
        center = palm_center(pts)
        pinch = np.linalg.norm(pts[THUMB_TIP] - pts[INDEX_TIP]) / palm
        reach = np.linalg.norm(pts[INDEX_TIP] - center) / palm
        bends = {f: finger_bend(pts, f) for f in FINGERS}
        fingers = self.fingers.update(bends)
        return HandFeatures(pts, palm, center, pinch, reach, bends, fingers)

    def _debounce(self, raw):
        if raw == self.stable_pose:
            self.candidate, self.candidate_frames = raw, 0
            return self.stable_pose, False
        if raw == self.candidate:
            self.candidate_frames += 1
        else:
            self.candidate, self.candidate_frames = raw, 1
        active = self.stable_pose in (PINCH, FIST, VSIGN)
        need = config.POSE_EXIT_FRAMES if active else config.POSE_ENTER_FRAMES
        if self.candidate_frames >= need:
            self.stable_pose = raw
            self.candidate_frames = 0
            return raw, True
        return self.stable_pose, False

    def _end_grab(self, events):
        if self.grab_target is not None:
            events.append(("grab_end", {"target": self.grab_target}))
        self.grab_target = None

    def _reset_dwell(self):
        self.dwell_target = None
        self.dwell_done = False

    # -------------------------------------------------------------- main
    def update(self, norm_landmarks, now=None, hit_test=None):
        now = time.perf_counter() if now is None else now
        hit_test = hit_test or (lambda x, y: None)
        gf = GestureFrame()
        events = gf.events

        # ---------------- hand missing
        if norm_landmarks is None:
            lost_for = now - self.last_seen if self.last_seen is not None else 1e9
            if lost_for <= config.HAND_LOST_GRACE:
                # short dropout: keep the state, but never move anything
                gf.tracking = "HOLD"
                gf.state = self.state
                gf.pose = self.stable_pose
                gf.cursor = self.last_cursor
                gf.pts = self.last_pts
                gf.palm = self.last_palm
                gf.grab_target = self.grab_target
                return gf
            if self.state != IDLE or self.stable_pose != NONE:
                self._end_grab(events)
                events.append(("hand_lost", {}))
            self.state = IDLE
            self.stable_pose = self.candidate = NONE
            self.prev_center = None
            self.last_cursor = None
            self.last_pts = None
            self._reset_dwell()
            self.swipe_hist.clear()
            self.filter.reset()
            gf.tracking = "SEARCHING"
            return gf

        if self.last_seen is None or now - self.last_seen > config.HAND_LOST_GRACE:
            self.filter.reset()
            self.prev_center = None
        self.last_seen = now

        f = self._features(norm_landmarks, now)
        raw = classify_pose(f, self.stable_pose == PINCH)
        pose, changed = self._debounce(raw)
        # while the hand is changing pose, freeze all motion (no crossover)
        steady = raw == pose

        gf.hand_present = True
        gf.tracking = "LOCKED"
        gf.pose = pose
        gf.pts = f.pts
        gf.palm = f.palm
        gf.fingers = f.fingers
        gf.thumb_ext = thumb_extended(f.pts, f.palm)
        gf.five_open = gf.thumb_ext and all(s == "ext" for s in f.fingers.values())
        gf.center = (float(f.center[0]), float(f.center[1]))
        self.last_pts, self.last_palm = f.pts, f.palm

        index_tip = (float(f.pts[INDEX_TIP][0]), float(f.pts[INDEX_TIP][1]))
        pinch_pt = (float((f.pts[THUMB_TIP][0] + f.pts[INDEX_TIP][0]) / 2),
                    float((f.pts[THUMB_TIP][1] + f.pts[INDEX_TIP][1]) / 2))
        center = (float(f.center[0]), float(f.center[1]))

        # leaving a grab
        if self.state == GRAB and pose != PINCH:
            self._end_grab(events)
        if pose != POINT:
            self._reset_dwell()
            if pose != PINCH and pose != RELAXED:
                self.consumed = None         # a clear different gesture re-arms everything
                self.hover_target = None     # and forgets the last pointed-at button

        # ---------------- swipe (open hand, fast sideways)
        if raw == OPEN and pose in (OPEN, RELAXED):
            self.swipe_hist.append((now, center[0], center[1]))
            while self.swipe_hist and now - self.swipe_hist[0][0] > config.SWIPE_WINDOW:
                self.swipe_hist.popleft()
            t0, x0, y0 = self.swipe_hist[0]
            dx, dy = center[0] - x0, center[1] - y0
            if (abs(dx) / f.palm >= config.SWIPE_DISTANCE
                    and abs(dy) < 0.6 * abs(dx)
                    and now - self.last_swipe >= config.SWIPE_COOLDOWN):
                events.append(("swipe", {"direction": -1 if dx < 0 else 1}))
                self.last_swipe = now
                self.swipe_hist.clear()
        else:
            self.swipe_hist.clear()

        # ---------------- states
        if pose == POINT:
            gf.cursor = index_tip
            target = hit_test(*index_tip)
            gf.hover_target = target
            selectable = _selectable(target)
            if selectable and target[0] == "ui":
                self.hover_target, self.hover_time = target, now
                self.hover_point = index_tip
            if self.consumed is not None and target != self.consumed:
                self.consumed = None         # finger left the activated target: re-arm
            if selectable and target == self.dwell_target:
                self.dwell_last_on = now
            elif now - self.dwell_last_on > config.DWELL_RADIUS_GRACE or self.dwell_target is None:
                if selectable:
                    self.dwell_target = target
                    self.dwell_start = now
                    self.dwell_last_on = now
                    self.dwell_done = target == self.consumed   # no repeat on the same key
                else:
                    self._reset_dwell()
            if self.dwell_target is not None and not self.dwell_done:
                progress = (now - self.dwell_start) / _dwell_time(self.dwell_target)
                gf.dwell_target = self.dwell_target
                gf.dwell_progress = min(progress, 1.0)
                if progress >= 1.0:
                    events.append(("select", {"target": self.dwell_target}))
                    self.dwell_done = True
                    self.consumed, self.consumed_src = self.dwell_target, "dwell"
                    self.state = HOVER
                else:
                    self.state = SELECT
            else:
                self.state = HOVER
            self.prev_center = None

        elif pose == PINCH:
            gf.cursor = pinch_pt
            if changed:                          # only where the pinch begins
                # Pinch-click: the UI target the finger pointed at a moment ago wins,
                # because the fingertip moves while the fingers close.
                recent = (self.hover_target is not None
                          and now - self.hover_time <= config.CLICK_MEMORY
                          and math.hypot(pinch_pt[0] - self.hover_point[0],
                                         pinch_pt[1] - self.hover_point[1]) <= f.palm)
                target = self.hover_target if recent else hit_test(*pinch_pt)
                self.hover_target = None
                if target is not None and target[0] == "ui":
                    # a deliberate second pinch may repeat a key (e.g. "LL"), but a
                    # pinch right after a dwell on the same key must not double-type
                    if target[1] is not None and (target != self.consumed
                                                  or self.consumed_src == "click"):
                        events.append(("click", {"target": target, "point": pinch_pt}))
                        self.consumed, self.consumed_src = target, "click"
                elif target is not None and target[0] in GRAB_KINDS:
                    self.grab_target = target
                    events.append(("grab_start", {"target": target, "point": pinch_pt}))
            if self.grab_target is not None:
                self.state = GRAB
                if steady:
                    events.append(
                        ("grab_move", {"target": self.grab_target, "point": pinch_pt}))
            else:
                self.state = IDLE              # pinch in empty space does nothing
            self.prev_center = None

        elif pose == FIST:
            self.state = ROTATE
            if self.prev_center is not None and not changed and steady:
                dx = center[0] - self.prev_center[0]
                dy = center[1] - self.prev_center[1]
                if math.hypot(dx, dy) > config.ROTATE_DEADZONE:
                    events.append(("rotate", {"dx": dx, "dy": dy}))
            self.prev_center = center

        elif pose == VSIGN:
            self.state = ZOOM
            if self.prev_center is not None and not changed and steady:
                dy = (self.prev_center[1] - center[1]) / f.palm   # up = positive
                if abs(dy) > config.ZOOM_DEADZONE:
                    events.append(("zoom", {"amount": dy * config.ZOOM_GAIN}))
            self.prev_center = center

        else:                                   # OPEN / RELAXED
            self.state = IDLE
            self.prev_center = None

        gf.state = self.state
        gf.grab_target = self.grab_target
        self.last_cursor = gf.cursor
        return gf
