"""
QUANTIX ULTIMATE - Stage 8
hud.py - top bar, clock, status chips, gesture tag, cursor, hints and toasts.
"""

import datetime

import cv2
import numpy as np

import config
import ui_kit as K

TOAST_SECONDS = 1.7
STATE_LABEL = {"HOVER": "HOVER", "SELECT": "SELECTING", "GRAB": "GRAB", "ROTATE": "ROTATE",
               "ZOOM": "ZOOM", "IDLE": "IDLE"}
HINTS = [("POINT", "hover"), ("HOLD", "select"), ("PINCH", "click / grab / draw"),
         ("FIST", "rotate"), ("V-SIGN", "zoom"), ("SWIPE", "next window"), ("OPEN", "idle")]
HINTS_ENERGY = [("POINT", "hover / select"), ("PINCH", "click / grab"), ("OPEN PALM", "summon core"),
                ("FIST", "rotate"), ("V-SIGN", "zoom"), ("2 PALMS", "shield")]
HINTS_CORE = [("MOVE", "core follows"), ("PINCH", "charge"), ("RELEASE + FLICK", "pulse"),
              ("FAST THROW / PUSH", "launch"), ("CIRCLE", "spin rings"), ("FIST 1 s", "dismiss")]


class HUD:
    def __init__(self, w, h, s, T):
        self.w, self.h, self.s, self.T = w, h, s, T
        self.top_h = int(56 * s)
        self.bottom_h = int(40 * s)
        self.toasts = []

    # ------------------------------------------------------------------ bars
    def draw_top(self, frame, glow, ctx, show_debug):
        if config.THEME == "glass":
            return self._draw_top_glass(frame, ctx, show_debug)
        s, T, w = self.s, self.T, self.w
        roi = frame[0:self.top_h].astype(np.float32)
        frame[0:self.top_h] = (roi * 0.3 + np.array((14, 8, 5), np.float32) * 0.7).astype(np.uint8)
        cv2.line(frame, (0, self.top_h), (w, self.top_h), K.scale(K.CYAN_SOFT, 0.8), 1, cv2.LINE_AA)
        # moving light along the bar edge
        k = (ctx.now * 0.12) % 1.0
        x0 = int(-w * 0.25 + k * w * 1.5)
        cv2.line(glow, (x0, self.top_h), (x0 + int(w * 0.25), self.top_h), K.CYAN, 3, cv2.LINE_AA)
        T(frame, config.APP_NAME, (int(24 * s), int(8 * s)), 26, K.CYAN, "lt", bold=True, spacing=6)
        T(frame, config.SUBTITLE, (int(26 * s), int(46 * s)), 9, K.GREY, "lm", spacing=2.5)
        clock = datetime.datetime.now().strftime("%H:%M:%S")
        T(frame, clock, (w // 2, int(22 * s)), 18, K.WHITE, "mm", bold=True, spacing=2)
        T(frame, config.TAGLINE, (w // 2, int(44 * s)), 9, K.VIOLET, "mm", spacing=3)
        if not show_debug:
            return
        m = ctx.metrics
        chips = [("FPS", m.get("app_fps", "--")), ("LATENCY", m.get("latency", "--")),
                 ("TRACKING", m.get("tracking", "--"))]
        x = w - int(18 * s)
        for label, value in reversed(chips):
            vw, _ = T.size(str(value), 13, bold=True)
            lw, _ = T.size(label, 9)
            cw = max(vw, lw) + int(20 * s)
            rect = (x - cw, int(9 * s), cw, int(38 * s))
            K.rounded_rect(frame, rect, int(8 * s), K.EDGE, 1)
            T(frame, label, (rect[0] + int(10 * s), rect[1] + int(5 * s)), 9, K.GREY, "lt")
            col = K.GREEN if value == "LOCKED" else (K.AMBER if value in ("HOLD", "SEARCHING")
                                                    else K.WHITE)
            T(frame, str(value), (rect[0] + int(10 * s), rect[1] + int(18 * s)), 13, col, "lt",
              bold=True)
            x = rect[0] - int(8 * s)

    def _draw_top_glass(self, frame, ctx, show_debug):
        """Stage 12: no bar - a quiet wordmark, the time, and stats only when asked for."""
        s, T, w = self.s, self.T, self.w
        T(frame, "Q U A N T I X", (int(28 * s), int(26 * s)), 13, K.scale(K.WHITE, 0.85), "lm", spacing=3)
        clock = datetime.datetime.now().strftime("%H:%M")
        T(frame, clock, (w - int(28 * s), int(26 * s)), 13, K.scale(K.WHITE, 0.85), "rm", spacing=2)
        if show_debug:
            m = ctx.metrics
            info = f"{m.get('app_fps', '--')} FPS   {m.get('latency', '--')}   {m.get('tracking', '--')}"
            T(frame, info, (w - int(28 * s), int(46 * s)), 9, K.GREY, "rm", spacing=1.5)

    def draw_hints(self, frame, energy=None):
        """energy: None = Stage 8 hints, False = energy available, True = core active."""
        s, T, w, h = self.s, self.T, self.w, self.h
        hints = HINTS if energy is None else (HINTS_CORE if energy else HINTS_ENERGY)
        y0 = h - self.bottom_h
        roi = frame[y0:h].astype(np.float32)
        frame[y0:h] = (roi * 0.35 + np.array((14, 8, 5), np.float32) * 0.65).astype(np.uint8)
        cv2.line(frame, (0, y0), (w, y0), K.scale(K.CYAN_SOFT, 0.8), 1, cv2.LINE_AA)
        parts = [(k, v, T.size(k, 11, bold=True)[0], T.size(v, 11)[0]) for k, v in hints]
        gap = int(22 * s)
        total = sum(a + b + int(6 * s) for _, _, a, b in parts) + gap * (len(parts) - 1)
        x = (w - total) // 2
        yc = y0 + self.bottom_h // 2
        for k, v, kw, vw in parts:
            T(frame, k, (x, yc), 11, K.CYAN, "lm", bold=True)
            T(frame, v, (x + kw + int(6 * s), yc), 11, K.GREY, "lm")
            x += kw + vw + int(6 * s) + gap

    # ------------------------------------------------------------------ toasts
    def toast(self, text, now, color=None):
        self.toasts = [t for t in self.toasts if now - t[1] < TOAST_SECONDS][-2:]
        self.toasts.append((text, now, color or K.CYAN))

    def draw_toasts(self, frame, now, cx):
        s, T = self.s, self.T
        self.toasts = [t for t in self.toasts if now - t[1] < TOAST_SECONDS]
        y = self.top_h + int(14 * s)
        for text, t0, col in self.toasts[-3:]:
            age = now - t0
            a = min(1.0, age / 0.15) * min(1.0, (TOAST_SECONDS - age) / 0.4)
            tw, th = T.size(text, 13, bold=True)
            rect = (cx - tw // 2 - int(16 * s), y, tw + int(32 * s), th + int(12 * s))
            K.glass(frame, rect, rect[3] // 2, opacity=0.7 * a, blur=False)
            K.rounded_rect(frame, rect, rect[3] // 2, K.scale(col, a), 1)
            T(frame, text, (cx, y + rect[3] // 2), 13, col, "mm", bold=True, alpha=a)
            y += rect[3] + int(6 * s)

    # ------------------------------------------------------------------ hand feedback
    def draw_cursor(self, frame, glow, gf, now):
        if gf is None or gf.cursor is None:
            return
        if config.THEME == "glass":
            return self._draw_cursor_glass(frame, glow, gf)
        s = self.s
        x, y = int(gf.cursor[0]), int(gf.cursor[1])
        if gf.state in ("HOVER", "SELECT"):
            r = int(14 * s)
            spin = int(now * 240) % 360
            cv2.ellipse(frame, (x, y), (r, r), spin, 0, 270, K.CYAN, 1, cv2.LINE_AA)
            cv2.circle(frame, (x, y), max(2, int(3 * s)), K.WHITE, -1, cv2.LINE_AA)
            cv2.circle(glow, (x, y), int(8 * s), K.CYAN, -1, cv2.LINE_AA)
            if gf.dwell_progress > 0:
                rr = r + int(6 * s)
                cv2.ellipse(frame, (x, y), (rr, rr), -90, 0, int(360 * gf.dwell_progress),
                            K.VIOLET, max(2, int(3 * s)), cv2.LINE_AA)
                cv2.ellipse(glow, (x, y), (rr, rr), -90, 0, int(360 * gf.dwell_progress),
                            K.VIOLET, max(5, int(9 * s)), cv2.LINE_AA)
        elif gf.state == "GRAB":
            cv2.circle(frame, (x, y), int(9 * s), K.VIOLET, -1, cv2.LINE_AA)
            cv2.circle(glow, (x, y), int(20 * s), K.VIOLET, -1, cv2.LINE_AA)
        elif gf.pose == "PINCH":
            cv2.circle(frame, (x, y), int(8 * s), K.GREY, 1, cv2.LINE_AA)

    def _draw_cursor_glass(self, frame, glow, gf):
        """Stage 12: a thin ring and a dot; the ring fills as you dwell."""
        s = self.s
        x, y = int(gf.cursor[0]), int(gf.cursor[1])
        r = int(13 * s)
        if gf.state == "GRAB":
            cv2.circle(frame, (x, y), int(7 * s), K.WHITE, -1, cv2.LINE_AA)
            cv2.circle(glow, (x, y), int(16 * s), K.scale(K.VIOLET, 0.6), -1, cv2.LINE_AA)
            return
        if gf.state in ("HOVER", "SELECT"):
            cv2.circle(frame, (x, y), r, K.scale(K.WHITE, 0.7), 1, cv2.LINE_AA)
            cv2.circle(frame, (x, y), max(2, int(2.5 * s)), K.WHITE, -1, cv2.LINE_AA)
            if gf.dwell_progress > 0:
                cv2.ellipse(frame, (x, y), (r, r), -90, 0, int(360 * gf.dwell_progress),
                            K.WHITE, max(2, int(2 * s)), cv2.LINE_AA)
                cv2.ellipse(glow, (x, y), (r, r), -90, 0, int(360 * gf.dwell_progress),
                            K.scale(K.CYAN, 0.7), max(3, int(5 * s)), cv2.LINE_AA)
        elif gf.pose == "PINCH":
            cv2.circle(frame, (x, y), int(6 * s), K.scale(K.WHITE, 0.6), 1, cv2.LINE_AA)

    def draw_gesture_tag(self, frame, glow, gf, grab_kind=None):
        """Small label next to the wrist showing the recognised gesture."""
        if gf is None or gf.pts is None or not gf.hand_present:
            return
        s, T = self.s, self.T
        wx, wy = gf.pts[0][0], gf.pts[0][1]
        state = gf.state
        if state == "GRAB":
            state = {"drag": "MOVE WINDOW", "canvas": "DRAWING", "obj": "GRAB OBJECT"}.get(grab_kind, "GRAB")
        label = f"{gf.pose}  ·  {STATE_LABEL.get(state, state)}" if gf.pose not in ("NONE",) else "SEARCHING"
        active = gf.state in ("GRAB", "ROTATE", "ZOOM", "SELECT")
        col = K.VIOLET if active else K.CYAN
        tw, th = T.size(label, 11, bold=True)
        x = int(wx - tw / 2 - 12 * s)
        y = int(wy + 18 * s)
        x = max(4, min(x, self.w - tw - int(28 * s)))
        y = max(self.top_h + 4, min(y, self.h - self.bottom_h - int(30 * s)))
        rect = (x, y, tw + int(24 * s), th + int(10 * s))
        K.glass(frame, rect, rect[3] // 2, opacity=0.7, blur=False)
        K.rounded_rect(frame, rect, rect[3] // 2, col, 1)
        if active:
            K.rounded_rect(glow, rect, rect[3] // 2, col, max(2, int(4 * s)))
        T(frame, label, (x + rect[2] // 2, y + rect[3] // 2), 11, col, "mm", bold=True)
