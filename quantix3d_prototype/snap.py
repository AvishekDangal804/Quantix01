"""
QUANTIX 3D PROTOTYPE - snap.py
Finger-snap detector from MediaPipe hand landmarks.

A snap = the thumb tip touches the middle fingertip ("ready"), then within a
moment the middle finger flicks away fast and the gap opens wide ("snap").
The index finger must NOT be the one touching the thumb (that is a pinch).
Raw landmarks are used (not the smoothed ones) because a snap lasts ~0.1 s.
"""

import math

THUMB_TIP, INDEX_TIP, MIDDLE_TIP, WRIST, MIDDLE_MCP = 4, 8, 12, 0, 9

READY_GAP = 0.38        # thumb-middle gap (palm sizes) that counts as "touching"
OPEN_GAP = 0.80         # gap after the flick
FLICK_SPEED = 5.0       # middle fingertip speed, palm sizes per second
WINDOW = 0.45           # seconds between touching and the flick
COOLDOWN = 1.2


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class SnapDetector:
    def __init__(self):
        self.ready_t = None
        self.last_snap = -10.0
        self.prev = None                 # (t, middle tip)
        self.count = 0

    def update(self, landmarks, now, w, h):
        """landmarks: (21, 3) normalised MediaPipe points, or None. True on a snap."""
        if landmarks is None:
            self.prev = None
            return False
        p = [(x * w, y * h) for x, y, _ in landmarks]
        palm = max(_dist(p[WRIST], p[MIDDLE_MCP]), 1.0)
        gap_mid = _dist(p[THUMB_TIP], p[MIDDLE_TIP]) / palm
        gap_idx = _dist(p[THUMB_TIP], p[INDEX_TIP]) / palm
        speed = 0.0
        if self.prev is not None and now > self.prev[0]:
            speed = _dist(p[MIDDLE_TIP], self.prev[1]) / palm / (now - self.prev[0])
        self.prev = (now, p[MIDDLE_TIP])
        if gap_mid < READY_GAP and gap_mid < gap_idx * 0.8:
            self.ready_t = now
            return False
        if (self.ready_t is not None and now - self.ready_t <= WINDOW and gap_mid > OPEN_GAP
                and speed > FLICK_SPEED and now - self.last_snap > COOLDOWN):
            self.ready_t = None
            self.last_snap = now
            self.count += 1
            return True
        if self.ready_t is not None and now - self.ready_t > WINDOW:
            self.ready_t = None
        return False
