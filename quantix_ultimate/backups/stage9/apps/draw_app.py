"""DRAW window: pinch inside the canvas to draw. Colour, brush, undo, clear."""

import cv2
import numpy as np

import config
import ui_kit as K
from ui_kit import Widget
from windows import App

COLORS = [("cyan", K.CYAN), ("blue", K.BLUE), ("violet", K.VIOLET),
          ("white", K.WHITE), ("green", K.GREEN), ("amber", K.AMBER)]


class DrawApp(App):
    wid = "draw"
    title = "DRAW"
    icon = "draw"
    size = (440, 276)

    def layout(self):
        s = self.s
        cw, ch = self.content_size
        bar = int(34 * s)
        g = int(6 * s)
        self.canvas_rect = (0, 0, cw, ch - bar - g)
        self.canvas = np.zeros((self.canvas_rect[3], cw, 3), np.uint8)
        self.undo = []
        self.color = COLORS[0][1]
        self.color_name = COLORS[0][0]
        self.brush = "M"
        self.last = None
        self.strokes = 0
        y = ch - bar
        self.widgets = []
        x = 0
        sw = int(28 * s)
        for name, col in COLORS:
            self.widgets.append(Widget(f"c_{name}", (x, y + (bar - sw) // 2, sw, sw), "", "swatch",
                                       color=col))
            x += sw + g
        x += g
        for b in ("S", "M", "L"):
            self.widgets.append(Widget(f"b_{b}", (x, y, int(30 * s), bar), b, "key", font=13))
            x += int(30 * s) + g
        x += g
        rest = cw - x
        bw = (rest - g) // 2
        self.widgets.append(Widget("undo", (x, y, bw, bar), "UNDO", font=12))
        self.widgets.append(Widget("clear", (x + bw + g, y, bw, bar), "CLEAR", font=12))

    def hit_test(self, lx, ly):
        x, y, w, h = self.canvas_rect
        if x <= lx <= x + w and y <= ly <= y + h:
            return ("canvas", self.wid)
        return super().hit_test(lx, ly)

    def is_on(self, widget_id, ctx):
        return widget_id == f"c_{self.color_name}" or widget_id == f"b_{self.brush}"

    def on_activate(self, widget_id, ctx):
        if widget_id.startswith("c_"):
            self.color_name = widget_id[2:]
            self.color = dict(COLORS)[self.color_name]
        elif widget_id.startswith("b_"):
            self.brush = widget_id[2:]
        elif widget_id == "undo":
            if self.undo:
                self.canvas = self.undo.pop()
                ctx.toast("UNDO")
            else:
                ctx.toast("NOTHING TO UNDO", K.AMBER)
        elif widget_id == "clear":
            if self.canvas.any():
                self._push_undo()
                self.canvas[:] = 0
            ctx.toast("CANVAS CLEARED")

    def _push_undo(self):
        self.undo.append(self.canvas.copy())
        self.undo = self.undo[-config.DRAW_UNDO_STEPS:]

    def on_pointer(self, phase, lx, ly, ctx):
        x, y, w, h = self.canvas_rect
        p = (int(min(max(lx - x, 0), w - 1)), int(min(max(ly - y, 0), h - 1)))
        size = max(1, int(config.BRUSH_SIZES[self.brush] * self.s))
        if phase == "down":
            self._push_undo()
            self.last = p
            cv2.circle(self.canvas, p, size // 2 + 1, self.color, -1, cv2.LINE_AA)
            self.strokes += 1
        elif phase == "move" and self.last is not None:
            cv2.line(self.canvas, self.last, p, self.color, size, cv2.LINE_AA)
            self.last = p
        elif phase == "up":
            self.last = None

    def draw(self, frame, glow, ox, oy, ctx, view):
        s, T = self.s, ctx.T
        x, y, w, h = self.canvas_rect
        X, Y = ox + x, oy + y
        H, W = frame.shape[:2]
        if X < 0 or Y < 0 or X + w > W or Y + h > H:
            self.draw_widgets(frame, glow, ox, oy, ctx, view)
            return
        roi = frame[Y:Y + h, X:X + w]
        roi[:] = (roi.astype(np.float32) * 0.45 + np.array((20, 12, 6), np.float32) * 0.55).astype(np.uint8)
        step = int(24 * s)
        for gx in range(step, w, step):
            cv2.line(roi, (gx, 0), (gx, h), (45, 30, 18), 1)
        for gy in range(step, h, step):
            cv2.line(roi, (0, gy), (w, gy), (45, 30, 18), 1)
        mask = self.canvas.any(axis=2)
        roi[mask] = self.canvas[mask]
        groi = glow[Y:Y + h, X:X + w]
        cv2.max(groi, (self.canvas * 0.7).astype(np.uint8), dst=groi)
        K.rounded_rect(frame, (X, Y, w, h), int(6 * s), K.EDGE, 1)
        if not mask.any():
            T(frame, "PINCH AND MOVE TO DRAW", (X + w // 2, Y + h // 2), 13, K.GREY, "mm",
              bold=True, spacing=2)
        self.draw_widgets(frame, glow, ox, oy, ctx, view)
