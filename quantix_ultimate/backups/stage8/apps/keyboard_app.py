"""KEYBOARD window: a QWERTY keyboard operated by the index finger.

Select a key by pointing at it and holding still (KEY_DWELL_TIME), or point
and pinch for a faster click.  A key never repeats until the finger leaves it
(enforced by the gesture engine).  Typed text goes into the shared TextBuffer,
shown in the field at the top and in the NOTES window.
"""

import time

import cv2

import config
import ui_kit as K
from ui_kit import Widget
from windows import App


class TextBuffer:
    """The text typed with the virtual keyboard (shared with NOTES)."""

    def __init__(self, max_chars=None):
        self.text = ""
        self.caps = False
        self.max_chars = max_chars or config.TEXT_MAX_CHARS
        self.last_edit = 0.0

    def insert(self, ch):
        if len(self.text) >= self.max_chars:
            return False
        if ch.isalpha():
            ch = ch.upper() if self.caps else ch.lower()
        self.text += ch
        self.last_edit = time.perf_counter()
        return True

    def backspace(self):
        if not self.text:
            return False
        self.text = self.text[:-1]
        self.last_edit = time.perf_counter()
        return True

    def newline(self):
        return self.insert("\n")

    def clear(self):
        had = bool(self.text)
        self.text = ""
        return had

    @property
    def current_line(self):
        return self.text.split("\n")[-1]


ROWS = [
    list("1234567890"),
    list("QWERTYUIOP"),
    list("ASDFGHJKL") + ["BKSP"],
    ["CAPS"] + list("ZXCVBNM") + [",", "."],
]
BOTTOM = [("CLEAR", 1.5), ("SPACE", 5.0), ("ENTER", 2.0), ("HIDE", 1.5)]
SPECIAL_LABEL = {"BKSP": "DEL", "CAPS": "CAPS", "SPACE": "SPACE", "ENTER": "ENTER",
                 "CLEAR": "CLEAR", "HIDE": "HIDE"}


class KeyboardApp(App):
    wid = "keyboard"
    title = "VIRTUAL KEYBOARD"
    icon = "keyboard"

    def __init__(self, s):
        self.u = config.KEYBOARD_KEY_SIZE
        self.g = config.KEYBOARD_KEY_GAP
        self.field_h = 44
        row_w = 10 * self.u + 9 * self.g
        h = self.field_h + 8 + 5 * self.u + 4 * self.g
        self.size = (row_w, h)
        super().__init__(s)

    def layout(self):
        s = self.s
        u, g = int(self.u * s), int(self.g * s)
        row_w = 10 * u + 9 * g
        y0 = int((self.field_h + 8) * s)
        self.widgets = []
        for r, row in enumerate(ROWS):
            y = y0 + r * (u + g)
            for c, key in enumerate(row):
                label = SPECIAL_LABEL.get(key, key)
                self.widgets.append(Widget(f"k_{key}", (c * (u + g), y, u, u), label, "key",
                                           dwell=config.KEY_DWELL_TIME,
                                           font=11 if key in SPECIAL_LABEL else 17))
        y = y0 + 4 * (u + g)
        avail = row_w - (len(BOTTOM) - 1) * g
        x = 0
        for key, weight in BOTTOM:
            w = int(avail * weight / 10)
            self.widgets.append(Widget(f"k_{key}", (x, y, w, u), SPECIAL_LABEL[key], "key",
                                       dwell=config.KEY_DWELL_TIME, font=12))
            x += w + g
        self.field = (0, 0, row_w, int(self.field_h * s))

    def is_on(self, widget_id, ctx):
        return widget_id == "k_CAPS" and ctx.text.caps

    def on_activate(self, widget_id, ctx):
        key = widget_id[2:]
        tb = ctx.text
        ok = True
        if key == "BKSP":
            ok = tb.backspace()
        elif key == "SPACE":
            ok = tb.insert(" ")
        elif key == "ENTER":
            ok = tb.newline()
        elif key == "CLEAR":
            ok = tb.clear()
            ctx.toast("TEXT CLEARED")
        elif key == "CAPS":
            tb.caps = not tb.caps
        elif key == "HIDE":
            ctx.wm.close(self.wid, ctx.now)
            ctx.toast("KEYBOARD HIDDEN")
        else:
            ok = tb.insert(key)
        ctx.sound.play("key" if ok else "deny")
        ctx.stats["keys"] = ctx.stats.get("keys", 0) + 1

    def draw(self, frame, glow, ox, oy, ctx, view):
        s, T = self.s, ctx.T
        # live letter case on the keys
        for w in self.widgets:
            key = w.id[2:]
            if len(key) == 1 and key.isalpha():
                w.label = key.upper() if ctx.text.caps else key.lower()
        # text field
        fx_, fy, fw, fh = self.field
        rect = (ox + fx_, oy + fy, fw, fh)
        K.rounded_rect(frame, rect, int(8 * s), (20, 12, 6), -1)
        K.rounded_rect(frame, rect, int(8 * s), K.CYAN_SOFT, 1)
        line = ctx.text.current_line
        max_w = fw - int(110 * s)
        shown = line
        while shown and T.size(shown, 17)[0] > max_w:
            shown = shown[1:]
        tx = ox + fx_ + int(12 * s)
        ty = oy + fy + fh // 2
        if shown:
            T(frame, shown, (tx, ty), 17, K.WHITE, "lm", spacing=1)
        elif not ctx.text.text:
            T(frame, "Point at a key and hold, or point and pinch", (tx, ty), 12, K.GREY, "lm")
        cw = T.size(shown, 17, spacing=1)[0] if shown else 0
        if int(ctx.now * 2) % 2 == 0:
            cx = tx + cw + int(3 * s)
            cv2.line(frame, (cx, ty - int(11 * s)), (cx, ty + int(11 * s)), K.CYAN, max(1, int(2 * s)))
        info = f"{'CAPS  ' if ctx.text.caps else ''}{len(ctx.text.text)} CH"
        T(frame, info, (ox + fx_ + fw - int(12 * s), ty), 10,
          K.VIOLET if ctx.text.caps else K.GREY, "rm", bold=True)
        self.draw_widgets(frame, glow, ox, oy, ctx, view)
