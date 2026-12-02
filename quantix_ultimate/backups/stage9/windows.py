"""
QUANTIX ULTIMATE - Stage 8
windows.py - floating glass windows and the window manager.

A window hosts one "app" (OBJECTS, KEYBOARD, NOTES, DRAW, CALC, SYSTEM).
The manager handles z-order, focus, open/close animation, dragging by the
title bar, hit-testing and routing of activations to the app.

Target ids used by the gesture engine:
    ("ui", "<wid>:<widget>", dwell)   a button/key inside window <wid>
    ("ui", "<wid>:__close")           the window's close button
    ("drag", "<wid>")                 the title bar (pinch to move)
    ("canvas", "<wid>")               a drawing surface (pinch to draw)
    ("ui", None)                      window background (blocks objects behind)
"""

import math

import cv2

import config
import fx as fx_mod
import ui_kit as K

OPEN_SECONDS = 0.28
CLOSE_SECONDS = 0.22


class App:
    """Base class for window content. Coordinates are local to the content area."""

    wid = "app"
    title = "APP"
    icon = "app"
    size = (300, 300)                  # content size at 720p

    def __init__(self, s):
        self.s = s
        self.widgets = []
        self.content_size = (int(self.size[0] * s), int(self.size[1] * s))
        self.layout()

    def layout(self):
        pass

    # --- input
    def hit_test(self, lx, ly):
        for w in self.widgets:
            x, y, ww, hh = w.rect
            if x <= lx <= x + ww and y <= ly <= y + hh:
                return ("ui", f"{self.wid}:{w.id}", w.dwell)
        return ("ui", None)

    def on_activate(self, widget_id, ctx):
        pass

    def on_pointer(self, phase, lx, ly, ctx):
        """phase: 'down' | 'move' | 'up' for canvas apps."""
        pass

    # --- state helpers for drawing
    def is_on(self, widget_id, ctx):
        return False

    def sub_text(self, widget_id, ctx):
        return None

    def draw(self, frame, glow, ox, oy, ctx, view):
        """Default: draw all widgets. view = per-frame hover/progress/flash info."""
        self.draw_widgets(frame, glow, ox, oy, ctx, view)

    def draw_widgets(self, frame, glow, ox, oy, ctx, view, widgets=None):
        for w in (widgets if widgets is not None else self.widgets):
            x, y, ww, hh = w.rect
            tid = f"{self.wid}:{w.id}"
            K.draw_widget(frame, glow, ctx.T, w, (ox + x, oy + y, ww, hh), self.s,
                          hover=view.hover == tid,
                          progress=view.progress if view.dwell == tid else 0.0,
                          on=self.is_on(w.id, ctx),
                          flash=view.flash(tid, ctx.now),
                          sub=self.sub_text(w.id, ctx))


class View:
    """What the hand is doing this frame, for highlighting."""

    def __init__(self):
        self.hover = None
        self.dwell = None
        self.progress = 0.0
        self.flashes = {}

    def flash(self, tid, now):
        t0 = self.flashes.get(tid)
        if t0 is None:
            return 0.0
        k = 1.0 - (now - t0) / config.KEY_FLASH_SECONDS
        return max(0.0, k)


class Window:
    def __init__(self, app, x, y, s):
        self.app = app
        self.wid = app.wid
        self.s = s
        self.title_h = int(34 * s)
        self.pad = int(12 * s)
        cw, ch = app.content_size
        self.w = cw + 2 * self.pad
        self.h = ch + self.title_h + self.pad
        self.x, self.y = float(x), float(y)
        self.home = (float(x), float(y))
        self.state = "closed"            # opening | open | closing | closed
        self.t0 = -10.0
        self.phase = (hash(self.wid) % 100) / 100 * 2 * math.pi

    def offset(self, now, dragging):
        if dragging or config.WINDOW_FLOAT <= 0:
            return 0
        return int(math.sin(now * 0.9 + self.phase) * config.WINDOW_FLOAT * self.s)

    def rect(self, now=0.0, dragging=False):
        return (int(self.x), int(self.y) + self.offset(now, dragging), self.w, self.h)

    def visible(self):
        return self.state in ("opening", "open", "closing")

    def alpha(self, now):
        if self.state == "opening":
            return min(1.0, (now - self.t0) / OPEN_SECONDS)
        if self.state == "closing":
            return max(0.0, 1.0 - (now - self.t0) / CLOSE_SECONDS)
        return 1.0 if self.state == "open" else 0.0


class WindowManager:
    def __init__(self, apps, workspace, s):
        """apps: list of App; workspace: (x0, y0, x1, y1) where windows may go."""
        self.s = s
        self.workspace = workspace
        self.windows = {}
        self.order = []                  # z-order, last = top
        self.drag = None                 # (wid, offset_x, offset_y)
        self.now = 0.0
        self.view = View()
        for app in apps:
            x, y = self._default_pos(app)
            self.windows[app.wid] = Window(app, x, y, s)
            self.order.append(app.wid)

    # ------------------------------------------------------------------ layout
    def _default_pos(self, app):
        s = self.s
        x0, y0, x1, y1 = self.workspace
        cw, ch = app.content_size
        w = cw + int(24 * s)
        h = ch + int(46 * s)
        if app.wid == "keyboard":
            pos = config.KEYBOARD_POSITION
            if isinstance(pos, (tuple, list)):
                return pos[0] * s, pos[1] * s
            return (x0 + x1 - w) / 2, y1 - h
        spots = {
            "objects": (x0, y0),
            "notes": (x1 - w, y0),
            "draw": ((x0 + x1 - w) / 2, y0),
            "calc": (x1 - w, y1 - h),
            "system": (x0, y1 - h),
        }
        return spots.get(app.wid, (x0 + 40 * s, y0 + 40 * s))

    def reset_layout(self):
        for win in self.windows.values():
            win.x, win.y = self._default_pos(win.app)
            win.home = (win.x, win.y)

    def _clamp(self, win, x, y):
        x0, y0, x1, y1 = self.workspace
        return (min(max(x, x0), x1 - win.w), min(max(y, y0), y1 - win.h))

    # ------------------------------------------------------------------ open / close / focus
    def is_open(self, wid):
        w = self.windows.get(wid)
        return w is not None and w.state in ("opening", "open")

    def open(self, wid, now):
        win = self.windows[wid]
        if win.state in ("opening", "open"):
            self.focus(wid)
            return False
        win.state, win.t0 = "opening", now
        self.focus(wid)
        return True

    def close(self, wid, now):
        win = self.windows[wid]
        if win.state in ("closed", "closing"):
            return False
        win.state, win.t0 = "closing", now
        if self.drag and self.drag[0] == wid:
            self.drag = None
        return True

    def toggle(self, wid, now):
        if self.is_open(wid):
            self.close(wid, now)
            return False
        self.open(wid, now)
        return True

    def focus(self, wid):
        if wid in self.order:
            self.order.remove(wid)
            self.order.append(wid)

    @property
    def focused(self):
        for wid in reversed(self.order):
            if self.is_open(wid):
                return wid
        return None

    def cycle_focus(self, direction):
        open_ids = [w for w in self.order if self.is_open(w)]
        if len(open_ids) < 2:
            return open_ids[0] if open_ids else None
        if direction > 0:
            nxt = open_ids[0]            # bottom-most comes to the top
        else:
            nxt = open_ids[-2]           # previous window
        self.focus(nxt)
        return nxt

    def update(self, now):
        self.now = now
        for win in self.windows.values():
            if win.state == "opening" and now - win.t0 >= OPEN_SECONDS:
                win.state = "open"
            elif win.state == "closing" and now - win.t0 >= CLOSE_SECONDS:
                win.state = "closed"

    # ------------------------------------------------------------------ input
    def hit_test(self, x, y):
        for wid in reversed(self.order):
            win = self.windows[wid]
            if win.state not in ("opening", "open"):
                continue
            dragging = self.drag is not None and self.drag[0] == wid
            wx, wy, ww, wh = win.rect(self.now, dragging)
            if not (wx <= x <= wx + ww and wy <= y <= wy + wh):
                continue
            if y <= wy + win.title_h:
                cs = win.title_h
                if x >= wx + ww - cs:
                    return ("ui", f"{wid}:__close")
                return ("drag", wid)
            lx, ly = x - wx - win.pad, y - wy - win.title_h
            t = win.app.hit_test(lx, ly)
            return t if t is not None else ("ui", None)
        return None

    def split(self, target_id):
        wid, _, widget = target_id.partition(":")
        return wid, widget

    def activate(self, target_id, ctx):
        """Runs a button / key. Returns True when something happened."""
        wid, widget = self.split(target_id)
        if wid not in self.windows:
            return False
        self.focus(wid)
        self.view.flashes[target_id] = ctx.now
        if widget == "__close":
            self.close(wid, ctx.now)
            return True
        self.windows[wid].app.on_activate(widget, ctx)
        return True

    def begin_drag(self, wid, point):
        win = self.windows.get(wid)
        if win is None:
            return
        self.focus(wid)
        self.drag = (wid, win.x - point[0], win.y - point[1])

    def drag_to(self, point):
        if not self.drag:
            return
        wid, ox, oy = self.drag
        win = self.windows[wid]
        tx, ty = self._clamp(win, point[0] + ox, point[1] + oy)
        win.x += (tx - win.x) * 0.6           # light smoothing on top of the filter
        win.y += (ty - win.y) * 0.6

    def end_drag(self):
        self.drag = None

    def local_point(self, wid, point):
        win = self.windows[wid]
        wx, wy, _, _ = win.rect(self.now, False)
        return point[0] - wx - win.pad, point[1] - wy - win.title_h

    # ------------------------------------------------------------------ drawing
    def draw(self, frame, glow, ctx):
        now, s = ctx.now, self.s
        focused = self.focused
        for wid in self.order:
            win = self.windows[wid]
            if not win.visible():
                continue
            a = win.alpha(now)
            if a <= 0.01:
                continue
            dragging = self.drag is not None and self.drag[0] == wid
            x, y, w, h = win.rect(now, dragging)
            slide = int((1 - a) * 14 * s) * (1 if win.state == "opening" else -1)
            y += slide
            pad = int(26 * s)
            H, W = frame.shape[:2]
            rx0, ry0 = max(x - pad, 0), max(y - pad, 0)
            rx1, ry1 = min(x + w + pad, W), min(y + h + pad + int(10 * s), H)
            before = frame[ry0:ry1, rx0:rx1].copy() if a < 1 else None
            gbefore = glow[ry0:ry1, rx0:rx1].copy() if a < 1 else None

            self._draw_window(frame, glow, win, (x, y, w, h), wid == focused, ctx)

            if before is not None:
                roi = frame[ry0:ry1, rx0:rx1]
                roi[:] = cv2.addWeighted(before, 1 - a, roi, a, 0)
                groi = glow[ry0:ry1, rx0:rx1]
                groi[:] = cv2.addWeighted(gbefore, 1 - a, groi, a, 0)

    def _draw_window(self, frame, glow, win, rect, focused, ctx):
        s, T, now = self.s, ctx.T, ctx.now
        x, y, w, h = rect
        r = int(14 * s)
        K.shadow(frame, rect, r, s)
        K.glass(frame, rect, r, opacity=0.68 if focused else 0.6)
        edge = K.CYAN if focused else K.EDGE
        K.rounded_rect(frame, rect, r, edge, 1)
        if focused:
            K.rounded_rect(glow, rect, r, K.scale(K.BLUE, 0.5), max(2, int(4 * s)))
            fx_mod.border_runner(frame, glow, rect, r, now + win.phase, K.CYAN, s=s)
        # title bar
        th = win.title_h
        cv2.line(frame, (x + r, y + th), (x + w - r, y + th), K.scale(K.CYAN_SOFT, 0.7), 1,
                 cv2.LINE_AA)
        K.icon(frame, win.app.icon, (x + int(22 * s), y + th // 2), int(9 * s),
               K.CYAN if focused else K.GREY, now)
        T(frame, win.app.title, (x + int(40 * s), y + th // 2), 13,
          K.WHITE if focused else K.GREY, "lm", bold=True, spacing=2)
        # close button
        cx = x + w - th // 2
        tid = f"{win.wid}:__close"
        hov = self.view.hover == tid
        prog = self.view.progress if self.view.dwell == tid else 0
        cv2.circle(frame, (cx, y + th // 2), int(10 * s), K.RED if hov else K.EDGE, 1, cv2.LINE_AA)
        K.icon(frame, "close", (cx, y + th // 2), int(8 * s), K.RED if hov else K.GREY)
        if prog > 0:
            cv2.ellipse(frame, (cx, y + th // 2), (int(13 * s), int(13 * s)), -90, 0,
                        int(360 * prog), K.RED, max(2, int(2 * s)), cv2.LINE_AA)
        # drag hint
        if self.drag and self.drag[0] == win.wid:
            T(frame, "MOVING", (x + w - th - int(8 * s), y + th // 2), 10, K.VIOLET, "rm",
              bold=True)
        if focused and ctx.settings.get("tog_scan", True):
            fx_mod.scanline(frame, glow, (x + 2, y + th, w - 4, h - th - 2), now + win.phase,
                            period=6.0, s=s)
        win.app.draw(frame, glow, x + win.pad, y + th, ctx, self.view)
