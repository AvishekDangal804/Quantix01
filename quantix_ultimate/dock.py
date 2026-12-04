"""
QUANTIX ULTIMATE - Stage 8
dock.py - the app launcher on the left edge (opens / closes windows).
"""

import cv2

import config
import ui_kit as K

ENTRIES = [("objects", "OBJECTS"), ("keyboard", "KEYBOARD"), ("notes", "NOTES"),
           ("draw", "DRAW"), ("calc", "CALCULATOR"), ("system", "SYSTEM")]


class Dock:
    def __init__(self, s, top, bottom):
        self.s = s
        self.cell = int(58 * s)
        self.x = int(14 * s)
        self.w = int(64 * s)
        n = len(ENTRIES)
        h = n * self.cell + int(16 * s)
        self.y = int((top + bottom - h) / 2)
        self.h = h

    @property
    def right(self):
        return self.x + self.w

    def _cell_rect(self, i):
        return (self.x + int(4 * self.s), self.y + int(8 * self.s) + i * self.cell,
                self.w - int(8 * self.s), self.cell - int(6 * self.s))

    def hit_test(self, x, y):
        if not (self.x <= x <= self.x + self.w and self.y <= y <= self.y + self.h):
            return None
        for i, (wid, _) in enumerate(ENTRIES):
            cx, cy, cw, ch = self._cell_rect(i)
            if cy <= y <= cy + ch:
                return ("ui", f"dock:{wid}")
        return ("ui", None)

    def draw(self, frame, glow, ctx, view, cursor=None):
        """Stage 12: the dock fades back when the hand is not near it."""
        a = 1.0
        if config.DOCK_IDLE_ALPHA < 1.0:
            near = cursor is not None and cursor[0] < self.right + 140 * self.s
            busy = view.hover is not None and str(view.hover).startswith("dock:")
            target = 1.0 if (near or busy) else config.DOCK_IDLE_ALPHA
            self._alpha = getattr(self, "_alpha", target)
            self._alpha += (target - self._alpha) * 0.2
            a = self._alpha
        if a >= 0.99:
            return self._draw(frame, glow, ctx, view)
        H, W = frame.shape[:2]
        x0, y0 = max(0, self.x - 4), max(0, self.y - 4)
        x1 = min(W, self.right + int(260 * self.s))
        y1 = min(H, self.y + self.h + 4)
        before = frame[y0:y1, x0:x1].copy()
        gbefore = glow[y0:y1, x0:x1].copy()
        self._draw(frame, glow, ctx, view)
        cv2.addWeighted(frame[y0:y1, x0:x1], a, before, 1 - a, 0, dst=frame[y0:y1, x0:x1])
        cv2.addWeighted(glow[y0:y1, x0:x1], a, gbefore, 1 - a, 0, dst=glow[y0:y1, x0:x1])

    def _draw(self, frame, glow, ctx, view):
        s, T, now = self.s, ctx.T, ctx.now
        rect = (self.x, self.y, self.w, self.h)
        K.shadow(frame, rect, int(16 * s), s)
        K.glass(frame, rect, int(16 * s), opacity=0.66)
        K.rounded_rect(frame, rect, int(16 * s), K.EDGE, 1)
        for i, (wid, label) in enumerate(ENTRIES):
            x, y, w, h = self._cell_rect(i)
            tid = f"dock:{wid}"
            hover = view.hover == tid
            is_open = ctx.wm.is_open(wid)
            focused = ctx.wm.focused == wid
            if hover or focused:
                K.rounded_rect(frame, (x, y, w, h), int(10 * s), K.INK_HOVER, -1)
            col = K.CYAN if (hover or focused) else (K.WHITE if is_open else K.GREY)
            K.icon(frame, wid, (x + w // 2, y + h // 2 - int(4 * s)), int(12 * s), col, now)
            if is_open:
                cv2.circle(frame, (x + w // 2, y + h - int(6 * s)), max(2, int(3 * s)), K.VIOLET,
                           -1, cv2.LINE_AA)
                cv2.circle(glow, (x + w // 2, y + h - int(6 * s)), max(4, int(7 * s)), K.VIOLET,
                           -1, cv2.LINE_AA)
            if view.dwell == tid and view.progress > 0:
                cv2.ellipse(frame, (x + w // 2, y + h // 2 - int(4 * s)),
                            (int(22 * s), int(22 * s)), -90, 0, int(360 * view.progress),
                            K.VIOLET, max(2, int(3 * s)), cv2.LINE_AA)
            if hover:
                tw, th = T.size(label, 12, bold=True)
                tip = (self.right + int(10 * s), y + h // 2 - int(14 * s), tw + int(24 * s), int(28 * s))
                K.glass(frame, tip, int(8 * s), opacity=0.75, blur=False)
                K.rounded_rect(frame, tip, int(8 * s), K.CYAN, 1)
                state = "CLOSE" if is_open else "OPEN"
                T(frame, label, (tip[0] + int(12 * s), tip[1] + tip[3] // 2), 12, K.WHITE, "lm",
                  bold=True)
                T(frame, state, (tip[0] + tip[2] + int(8 * s), tip[1] + tip[3] // 2), 10,
                  K.VIOLET, "lm", bold=True)
