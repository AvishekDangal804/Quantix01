"""NOTES window: a text editor view of everything typed on the virtual keyboard."""

import datetime

import cv2

import config
import ui_kit as K
from ui_kit import Widget
from windows import App


def wrap(T, text, size, max_w):
    """Word-wrap text into lines that fit max_w pixels."""
    lines = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            trial = (cur + " " + w) if cur else w
            if T.size(trial, size, spacing=0.5)[0] <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            while T.size(w, size, spacing=0.5)[0] > max_w and len(w) > 1:   # very long word
                cut = len(w)
                while cut > 1 and T.size(w[:cut], size, spacing=0.5)[0] > max_w:
                    cut -= 1
                lines.append(w[:cut])
                w = w[cut:]
            cur = w
        lines.append(cur)
    return lines


class NotesApp(App):
    wid = "notes"
    title = "NOTES"
    icon = "notes"
    size = (360, 236)

    def layout(self):
        s = self.s
        cw, ch = self.content_size
        g = int(8 * s)
        bh = int(36 * s)
        bw = (cw - 2 * g) // 3
        y = ch - bh
        self.text_rect = (0, 0, cw, y - g)
        self.widgets = [
            Widget("keyboard", (0, y, bw, bh), "KEYBOARD", "toggle", font=11),
            Widget("clear", (bw + g, y, bw, bh), "CLEAR"),
            Widget("save", (2 * (bw + g), y, bw, bh), "SAVE .TXT", font=12),
        ]
        self.saved_as = None

    def is_on(self, widget_id, ctx):
        return widget_id == "keyboard" and ctx.wm.is_open("keyboard")

    def on_activate(self, widget_id, ctx):
        if widget_id == "keyboard":
            shown = ctx.wm.toggle("keyboard", ctx.now)
            ctx.toast("KEYBOARD SHOWN" if shown else "KEYBOARD HIDDEN")
        elif widget_id == "clear":
            ctx.text.clear()
            ctx.toast("TEXT CLEARED")
        elif widget_id == "save":
            if not ctx.text.text.strip():
                ctx.toast("NOTHING TO SAVE", K.AMBER)
                ctx.sound.play("deny")
                return
            try:
                config.NOTES_DIR.mkdir(exist_ok=True)
                name = datetime.datetime.now().strftime("note_%Y%m%d_%H%M%S.txt")
                path = config.NOTES_DIR / name
                path.write_text(ctx.text.text, encoding="utf-8")
                self.saved_as = name
                ctx.toast(f"SAVED notes\\{name}")
            except OSError as exc:
                ctx.toast(f"SAVE FAILED: {exc.__class__.__name__}", K.RED)

    def draw(self, frame, glow, ox, oy, ctx, view):
        s, T = self.s, ctx.T
        x, y, w, h = self.text_rect
        rect = (ox + x, oy + y, w, h)
        K.rounded_rect(frame, rect, int(8 * s), (18, 11, 6), -1)
        K.rounded_rect(frame, rect, int(8 * s), K.EDGE, 1)
        size = 14
        pad = int(10 * s)
        line_h = int(20 * s)
        lines = wrap(T, ctx.text.text, size, w - 2 * pad) if ctx.text.text else [""]
        max_lines = max(1, (h - 2 * pad) // line_h)
        shown = lines[-max_lines:]
        for i, ln in enumerate(shown):
            T(frame, ln, (ox + x + pad, oy + y + pad + i * line_h), size, K.WHITE, "lt",
              spacing=0.5)
        if not ctx.text.text:
            T(frame, "Open the KEYBOARD and start typing.", (ox + x + pad, oy + y + pad), 12,
              K.GREY, "lt")
        elif int(ctx.now * 2) % 2 == 0:
            last = shown[-1]
            cx = ox + x + pad + (T.size(last, size, spacing=0.5)[0] if last else 0) + int(2 * s)
            cy = oy + y + pad + (len(shown) - 1) * line_h
            cv2.line(frame, (cx, cy + int(2 * s)), (cx, cy + line_h - int(2 * s)), K.CYAN,
                     max(1, int(2 * s)))
        words = len(ctx.text.text.split())
        T(frame, f"{len(lines)} LINES  {words} WORDS  {len(ctx.text.text)} CHARS",
          (ox + x + w - pad, oy + y + h - int(8 * s)), 9, K.GREY, "rb")
        self.draw_widgets(frame, glow, ox, oy, ctx, view)
