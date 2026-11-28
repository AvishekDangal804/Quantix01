"""
QUANTIX ULTIMATE - Stage 7
ui.py - holographic HUD: glass panels (OBJECTS / TOOLS / SYSTEM), buttons,
cards, dwell progress, cursor, status chips, hints and toast messages.

Text uses real fonts through Pillow (already in your .venv) when available,
otherwise it falls back to OpenCV's built-in font.
"""

import math
from dataclasses import dataclass

import cv2
import numpy as np

import config
import scene as scene_mod

try:
    from PIL import Image, ImageDraw, ImageFont
    _PIL = True
except ImportError:          # pragma: no cover
    _PIL = False


# ------------------------------------------------------------------ text
class TextRenderer:
    """Draws anti-aliased text from TrueType fonts, cached per string."""

    def __init__(self, scale=1.0):
        self.scale = scale
        self.cache = {}
        self.fonts = {}
        self.regular = self._find(config.FONT_CANDIDATES)
        self.bold = self._find(config.FONT_BOLD_CANDIDATES) or self.regular
        self.using_pil = _PIL and self.regular is not None

    @staticmethod
    def _find(paths):
        if not _PIL:
            return None
        for p in paths:
            try:
                ImageFont.truetype(p, 12)
                return p
            except OSError:
                continue
        return None

    def _font(self, size, bold):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(self.bold if bold else self.regular, size)
        return self.fonts[key]

    def _mask(self, text, size, bold, spacing):
        key = (text, size, bold, spacing)
        m = self.cache.get(key)
        if m is not None:
            return m
        font = self._font(size, bold)
        # letter spacing for the futuristic look
        widths = [font.getlength(ch) for ch in text]
        total = int(sum(widths) + spacing * max(len(text) - 1, 0)) + 4
        asc, desc = font.getmetrics()
        img = Image.new("L", (max(total, 1), asc + desc + 2), 0)
        d = ImageDraw.Draw(img)
        x = 1
        for ch, wch in zip(text, widths):
            d.text((x, 0), ch, font=font, fill=255)
            x += wch + spacing
        m = np.asarray(img, np.float32) / 255.0
        if len(self.cache) > 600:
            self.cache.clear()
        self.cache[key] = m
        return m

    def size(self, text, size, bold=False, spacing=None):
        px = max(8, int(round(size * self.scale)))
        sp = px * 0.08 if spacing is None else spacing * self.scale
        if self.using_pil:
            m = self._mask(text, px, bold, sp)
            return m.shape[1], m.shape[0]
        fs = px / 30.0
        (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
        return tw, th + base

    def __call__(self, frame, text, pos, size, color, anchor="lt", bold=False,
                 alpha=1.0, spacing=None):
        if not text:
            return
        px = max(8, int(round(size * self.scale)))
        sp = px * 0.08 if spacing is None else spacing * self.scale
        x, y = int(pos[0]), int(pos[1])
        if not self.using_pil:
            fs = px / 30.0
            (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
            x -= {"l": 0, "m": tw // 2, "r": tw}[anchor[0]]
            y += {"t": th, "m": th // 2, "b": 0}[anchor[1]]
            cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, fs,
                        color, 2 if bold else 1, cv2.LINE_AA)
            return
        m = self._mask(text, px, bold, sp)
        h, w = m.shape
        x -= {"l": 0, "m": w // 2, "r": w}[anchor[0]]
        y -= {"t": 0, "m": h // 2, "b": h}[anchor[1]]
        H, W = frame.shape[:2]
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
        if x0 >= x1 or y0 >= y1:
            return
        mm = m[y0 - y:y1 - y, x0 - x:x1 - x, None] * alpha
        roi = frame[y0:y1, x0:x1].astype(np.float32)
        roi = roi * (1 - mm) + np.array(color, np.float32) * mm
        frame[y0:y1, x0:x1] = roi.astype(np.uint8)


# ------------------------------------------------------------------ drawing helpers
_MASKS = {}


def _round_mask(w, h, r):
    key = (w, h, r)
    if key not in _MASKS:
        m = np.zeros((h, w), np.uint8)
        r = max(1, min(r, w // 2, h // 2))
        cv2.rectangle(m, (r, 0), (w - r - 1, h - 1), 255, -1)
        cv2.rectangle(m, (0, r), (w - 1, h - r - 1), 255, -1)
        for cx, cy in ((r, r), (w - r - 1, r), (r, h - r - 1), (w - r - 1, h - r - 1)):
            cv2.circle(m, (cx, cy), r, 255, -1, cv2.LINE_AA)
        _MASKS[key] = (m.astype(np.float32) / 255.0)[..., None]
    return _MASKS[key]


def rounded_rect(img, rect, r, color, thickness=1):
    x, y, w, h = [int(v) for v in rect]
    r = max(1, min(int(r), w // 2, h // 2))
    if thickness < 0:
        cv2.rectangle(img, (x + r, y), (x + w - r, y + h), color, -1)
        cv2.rectangle(img, (x, y + r), (x + w, y + h - r), color, -1)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)):
            cv2.circle(img, (cx, cy), r, color, -1, cv2.LINE_AA)
        return
    t = thickness
    cv2.line(img, (x + r, y), (x + w - r, y), color, t, cv2.LINE_AA)
    cv2.line(img, (x + r, y + h), (x + w - r, y + h), color, t, cv2.LINE_AA)
    cv2.line(img, (x, y + r), (x, y + h - r), color, t, cv2.LINE_AA)
    cv2.line(img, (x + w, y + r), (x + w, y + h - r), color, t, cv2.LINE_AA)
    cv2.ellipse(img, (x + r, y + r), (r, r), 180, 0, 90, color, t, cv2.LINE_AA)
    cv2.ellipse(img, (x + w - r, y + r), (r, r), 270, 0, 90, color, t, cv2.LINE_AA)
    cv2.ellipse(img, (x + r, y + h - r), (r, r), 90, 0, 90, color, t, cv2.LINE_AA)
    cv2.ellipse(img, (x + w - r, y + h - r), (r, r), 0, 0, 90, color, t, cv2.LINE_AA)


def glass(frame, rect, r, tint=None, opacity=0.62, blur=True):
    """Frosted glass: blur what is behind, then tint it."""
    tint = config.PANEL_TINT if tint is None else tint
    x, y, w, h = [int(v) for v in rect]
    H, W = frame.shape[:2]
    if x < 0 or y < 0 or x + w > W or y + h > H or w < 4 or h < 4:
        return
    roi = frame[y:y + h, x:x + w]
    src = roi
    if blur:
        small = cv2.resize(roi, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), 2.0)
        src = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    tinted = src.astype(np.float32) * (1 - opacity) + np.array(tint, np.float32) * opacity
    m = _round_mask(w, h, int(r))
    roi[:] = (roi.astype(np.float32) * (1 - m) + tinted * m).astype(np.uint8)


# ------------------------------------------------------------------ widgets
@dataclass
class Button:
    id: str
    label: str
    rect: tuple            # x, y, w, h relative to the panel content origin
    kind: str = "action"   # action | toggle | card
    sub: str = ""
    obj_kind: str = ""     # for cards: which mini icon to draw


PANELS = ["OBJECTS", "TOOLS", "SYSTEM"]
TOAST_SECONDS = 1.6


class UI:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = s = h / 720.0
        self.text = TextRenderer(s)
        self.panel = 0
        self.prev_panel = 0
        self.switch_time = -10.0
        self.switch_dir = 1
        self.tab_x = None
        self.toasts = []              # (text, time, color)

        # layout (pixels)
        self.top_h = int(64 * s)
        self.bottom_h = int(46 * s)
        self.panel_rect = (int(22 * s), int(82 * s), int(304 * s),
                           h - int(82 * s) - self.bottom_h - int(18 * s))
        px, py, pw, ph = self.panel_rect
        self.tab_h = int(40 * s)
        self.pad = int(14 * s)
        self.content_origin = (px + self.pad, py + self.tab_h + int(48 * s))
        self.content_w = pw - 2 * self.pad
        self.play_bounds = (px + pw + int(24 * s), self.top_h + int(16 * s),
                            w - int(24 * s), h - self.bottom_h - int(12 * s))
        self.buttons = self._build_buttons()

    # ------------------------------------------------------------------ layout
    def _build_buttons(self):
        s, cw = self.s, self.content_w
        gap = int(10 * s)
        half = (cw - gap) // 2
        card_h, btn_h = int(104 * s), int(66 * s)

        def grid(items, h, kind="action"):
            out = []
            for i, it in enumerate(items):
                r, c = divmod(i, 2)
                out.append(Button(it[0], it[1], (c * (half + gap), r * (h + gap), half, h),
                                  kind, it[2] if len(it) > 2 else "",
                                  it[3] if len(it) > 3 else ""))
            return out

        objects = grid([("sel_cube", "CUBE", "", "cube"), ("sel_sphere", "SPHERE", "", "sphere"),
                        ("sel_pyramid", "PYRAMID", "", "pyramid"), ("sel_core", "CORE", "", "core")],
                       card_h, "card")
        y = 2 * (card_h + gap)
        objects.append(Button("reset_sel", "RESET POSITION", (0, y, cw, int(60 * s)), "action",
                              "selected object"))
        tools = grid([("spawn_cube", "+ CUBE", "spawn"), ("spawn_sphere", "+ SPHERE", "spawn"),
                      ("spawn_pyramid", "+ PYRAMID", "spawn"), ("spawn_core", "+ CORE", "spawn"),
                      ("delete_sel", "DELETE", "selected"), ("reset_all", "RESET ALL", "scene")],
                     btn_h)
        system = grid([("tog_clean", "CLEAN FEED"), ("tog_hints", "HINTS"),
                       ("tog_particles", "PARTICLES"), ("tog_trails", "TRAILS"),
                       ("tog_skeleton", "SKELETON"), ("tog_bloom", "GLOW")],
                      btn_h, "toggle")
        return [objects, tools, system]

    def _tab_rects(self):
        px, py, pw, _ = self.panel_rect
        tw = (pw - 2 * self.pad) / 3
        return [(int(px + self.pad + i * tw), py + self.pad, int(tw), self.tab_h - int(4 * self.s))
                for i in range(3)]

    def _abs(self, b, dx=0):
        ox, oy = self.content_origin
        x, y, w, h = b.rect
        return (ox + x + dx, oy + y, w, h)

    # ------------------------------------------------------------------ input
    def hit_test(self, x, y):
        for i, (tx, ty, tw, th) in enumerate(self._tab_rects()):
            if tx <= x <= tx + tw and ty <= y <= ty + th:
                return ("ui", None) if i == self.panel else ("ui", f"tab_{i}")
        for b in self.buttons[self.panel]:
            bx, by, bw, bh = self._abs(b)
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return ("ui", b.id)
        px, py, pw, ph = self.panel_rect
        if px <= x <= px + pw and py <= y <= py + ph:
            return ("ui", None)                     # blocks grabbing behind the panel
        return None

    def switch(self, direction, now):
        self.set_panel((self.panel + direction) % 3, now, direction)

    def set_panel(self, idx, now, direction=None):
        if idx == self.panel:
            return
        self.prev_panel = self.panel
        self.switch_dir = direction if direction is not None else (1 if idx > self.panel else -1)
        self.panel = idx
        self.switch_time = now

    def toast(self, text, now, color=None):
        self.toasts = [t for t in self.toasts if now - t[1] < TOAST_SECONDS][-2:]
        self.toasts.append((text, now, color or config.CYAN))

    # ------------------------------------------------------------------ drawing
    def _mini_icon(self, frame, kind, center, size, color, now):
        verts, edges = (scene_mod.CORE_OUTER if kind == "core" else scene_mod.GEOMETRY[kind])
        R = scene_mod._rot_x(-0.4) @ scene_mod._rot_y(now * 0.8)
        v = verts @ R.T
        pts = (np.stack([v[:, 0], v[:, 1]], 1) * size + center).astype(np.int32)
        for a, b in edges:
            cv2.line(frame, tuple(pts[a]), tuple(pts[b]), color, 1, cv2.LINE_AA)

    def _button(self, frame, glow, b, rect, state, gf, alpha, now):
        s, T = self.s, self.text
        x, y, w, h = rect
        target = ("ui", b.id)
        hover = gf is not None and gf.dwell_target == target
        progress = gf.dwell_progress if hover else 0.0
        on = state.get(b.id, False) if b.kind == "toggle" else False
        selected_kind = b.kind == "card" and state.get("selected_kind") == b.obj_kind

        fill = (60, 40, 25) if hover else (34, 22, 14)
        glass(frame, rect, 10 * s, tint=fill, opacity=0.55 + 0.2 * hover, blur=False)
        edge = config.CYAN if hover else (config.VIOLET if (on or selected_kind) else config.CYAN_SOFT)
        rounded_rect(frame, rect, 10 * s, edge, 1)
        if hover or on or selected_kind:
            rounded_rect(glow, rect, 10 * s, edge, max(2, int(4 * s)))

        if b.kind == "card":
            self._mini_icon(frame, b.obj_kind, (x + w // 2, y + int(40 * s)), 22 * s,
                            config.CYAN if not selected_kind else config.VIOLET, now)
            T(frame, b.label, (x + w // 2, y + h - int(44 * s)), 14, config.WHITE, "mt",
              bold=True, alpha=alpha)
            count = state.get("counts", {}).get(b.obj_kind, 0)
            sub = "SELECTED" if selected_kind else (f"x{count}" if count else "spawn")
            T(frame, sub, (x + w // 2, y + h - int(22 * s)), 11,
              config.VIOLET if selected_kind else config.GREY, "mt", alpha=alpha)
        elif b.kind == "toggle":
            T(frame, b.label, (x + int(12 * s), y + int(14 * s)), 14, config.WHITE, "lt",
              bold=True, alpha=alpha)
            pill = (x + int(12 * s), y + h - int(26 * s), int(40 * s), int(16 * s))
            rounded_rect(frame, pill, 8 * s, config.VIOLET if on else config.GREY, -1 if on else 1)
            T(frame, "ON" if on else "OFF", (pill[0] + pill[2] + int(8 * s), pill[1] + pill[3] // 2),
              11, config.VIOLET if on else config.GREY, "lm", bold=on, alpha=alpha)
        else:
            T(frame, b.label, (x + int(12 * s), y + int(14 * s)), 14, config.WHITE, "lt",
              bold=True, alpha=alpha)
            if b.sub:
                T(frame, b.sub, (x + int(12 * s), y + h - int(12 * s)), 11, config.GREY, "lb",
                  alpha=alpha)

        if progress > 0:
            bw = int((w - 2 * int(8 * s)) * progress)
            y0 = y + h - int(5 * s)
            cv2.line(frame, (x + int(8 * s), y0), (x + int(8 * s) + bw, y0),
                     config.VIOLET, max(2, int(3 * s)), cv2.LINE_AA)
            cv2.line(glow, (x + int(8 * s), y0), (x + int(8 * s) + bw, y0),
                     config.VIOLET, max(4, int(8 * s)), cv2.LINE_AA)

    def draw_panel(self, frame, glow, gf, state, now):
        s, T = self.s, self.text
        px, py, pw, ph = self.panel_rect
        glass(frame, self.panel_rect, 16 * s)
        rounded_rect(frame, self.panel_rect, 16 * s, config.CYAN_SOFT, 1)
        cv2.line(frame, (px + int(20 * s), py), (px + pw - int(20 * s), py), config.CYAN, 1, cv2.LINE_AA)

        # tabs + sliding underline
        tabs = self._tab_rects()
        target_x = tabs[self.panel][0]
        self.tab_x = target_x if self.tab_x is None else self.tab_x + (target_x - self.tab_x) * 0.25
        for i, (tx, ty, tw, th) in enumerate(tabs):
            active = i == self.panel
            hover = gf is not None and gf.dwell_target == ("ui", f"tab_{i}")
            col = config.WHITE if active else (config.CYAN if hover else config.GREY)
            T(frame, PANELS[i], (tx + tw // 2, ty + th // 2), 13, col, "mm", bold=active)
            if hover and gf.dwell_progress > 0:
                cv2.line(frame, (tx + 6, ty + th), (tx + 6 + int((tw - 12) * gf.dwell_progress), ty + th),
                         config.VIOLET, 2, cv2.LINE_AA)
        ux = int(self.tab_x)
        tw = tabs[0][2]
        uy = tabs[0][1] + tabs[0][3] + int(2 * s)
        cv2.line(frame, (ux + 8, uy), (ux + tw - 8, uy), config.VIOLET, max(2, int(3 * s)), cv2.LINE_AA)
        cv2.line(glow, (ux + 8, uy), (ux + tw - 8, uy), config.VIOLET, max(5, int(8 * s)), cv2.LINE_AA)

        # section title
        ox, oy = self.content_origin
        subtitles = ["Point and hold to select", "Point and hold to use", "Point and hold to toggle"]
        T(frame, subtitles[self.panel], (ox, oy - int(10 * s)), 11, config.GREY, "lb")

        # content with slide + fade transition
        t = min((now - self.switch_time) / 0.32, 1.0)
        ease = 1 - (1 - t) ** 3
        dx = int((1 - ease) * self.switch_dir * 40 * s)
        cy0 = oy - int(4 * s)
        region = (px + 2, cy0, pw - 4, py + ph - cy0 - 2)
        before = frame[region[1]:region[1] + region[3], region[0]:region[0] + region[2]].copy() if t < 1 else None
        for b in self.buttons[self.panel]:
            self._button(frame, glow, b, self._abs(b, dx), state, gf, 1.0, now)
        if before is not None:
            roi = frame[region[1]:region[1] + region[3], region[0]:region[0] + region[2]]
            roi[:] = cv2.addWeighted(before, 1 - ease, roi, ease, 0)

        # live readout of the real scene state
        box = (px + self.pad, py + ph - int(112 * s), pw - 2 * self.pad, int(72 * s))
        glass(frame, box, 10 * s, tint=(26, 16, 10), opacity=0.5, blur=False)
        rounded_rect(frame, box, 10 * s, (90, 60, 35), 1)
        rows = [("SELECTED", state.get("sel_label") or "NONE"),
                ("SCALE", state.get("sel_scale") or "-"),
                ("OBJECTS", state.get("n_objects", "-"))]
        for i, (k, v) in enumerate(rows):
            yy = box[1] + int(16 * s) + i * int(20 * s)
            T(frame, k, (box[0] + int(12 * s), yy), 10, config.GREY, "lm")
            T(frame, str(v), (box[0] + box[2] - int(12 * s), yy), 12,
              config.VIOLET if i == 0 and v != "NONE" else config.WHITE, "rm", bold=i == 0)

        # panel footer
        T(frame, f"PANEL {self.panel + 1}/3  -  SWIPE TO SWITCH", (px + pw // 2, py + ph - int(14 * s)),
          10, config.GREY, "mb")

    def draw_top_bar(self, frame, glow, info, clean):
        s, T = self.s, self.text
        w = self.w
        overlay = frame[0:self.top_h].astype(np.float32)
        frame[0:self.top_h] = (overlay * 0.35 + np.array((14, 8, 6), np.float32) * 0.65).astype(np.uint8)
        cv2.line(frame, (0, self.top_h), (w, self.top_h), config.CYAN_SOFT, 1, cv2.LINE_AA)
        cv2.line(glow, (0, self.top_h), (int(w * 0.35), self.top_h), config.CYAN, 3, cv2.LINE_AA)
        T(frame, config.APP_NAME, (int(26 * s), int(8 * s)), 30, config.CYAN, "lt", bold=True,
          spacing=6)
        T(frame, config.TAGLINE, (int(28 * s), int(54 * s)), 10, config.GREY, "lm", spacing=3)

        if clean:
            return
        chips = [
            ("FPS", info.get("fps_text", "--")),
            ("TRACKING", info.get("tracking", "--")),
            ("GESTURE", info.get("gesture", "--")),
        ]
        x = w - int(22 * s)
        for label, value in reversed(chips):
            vw, _ = T.size(value, 14, bold=True)
            lw, _ = T.size(label, 10)
            cw = max(vw, lw) + int(24 * s)
            rect = (x - cw, int(12 * s), cw, int(42 * s))
            rounded_rect(frame, rect, 8 * s, (70, 50, 30), 1)
            T(frame, label, (rect[0] + int(12 * s), rect[1] + int(6 * s)), 10, config.GREY, "lt")
            col = config.GREEN if value in ("LOCKED",) else (
                config.AMBER if value in ("HOLD", "SEARCHING") else config.WHITE)
            T(frame, value, (rect[0] + int(12 * s), rect[1] + int(20 * s)), 14, col, "lt", bold=True)
            x = rect[0] - int(10 * s)

    def draw_hints(self, frame):
        s, T = self.s, self.text
        h, w = self.h, self.w
        y0 = h - self.bottom_h
        roi = frame[y0:h].astype(np.float32)
        frame[y0:h] = (roi * 0.4 + np.array((14, 8, 6), np.float32) * 0.6).astype(np.uint8)
        cv2.line(frame, (0, y0), (w, y0), config.CYAN_SOFT, 1, cv2.LINE_AA)
        items = [("POINT + HOLD", "select"), ("PINCH", "grab & move"), ("FIST", "rotate"),
                 ("V-SIGN UP / DOWN", "zoom"), ("SWIPE", "switch panel"), ("OPEN HAND", "idle")]
        parts = []
        for k, v in items:
            kw, _ = T.size(k, 12, bold=True)
            vw, _ = T.size(v, 12)
            parts.append((k, v, kw, vw))
        gap = int(30 * s)
        total = sum(kw + vw + int(8 * s) for _, _, kw, vw in parts) + gap * (len(parts) - 1)
        x = (w - total) // 2
        yc = y0 + self.bottom_h // 2
        for k, v, kw, vw in parts:
            T(frame, k, (x, yc), 12, config.CYAN, "lm", bold=True)
            T(frame, v, (x + kw + int(8 * s), yc), 12, config.GREY, "lm")
            x += kw + vw + int(8 * s) + gap

    def draw_toasts(self, frame, glow, now):
        s, T = self.s, self.text
        self.toasts = [t for t in self.toasts if now - t[1] < TOAST_SECONDS]
        bx0, _, bx1, _ = self.play_bounds
        cx = (bx0 + bx1) // 2
        y = self.top_h + int(22 * s)
        for text, t0, col in self.toasts[-2:]:
            age = now - t0
            a = min(1.0, age / 0.15) * min(1.0, (TOAST_SECONDS - age) / 0.4)
            tw, th = T.size(text, 15, bold=True)
            rect = (cx - tw // 2 - int(18 * s), y, tw + int(36 * s), th + int(14 * s))
            glass(frame, rect, rect[3] // 2, opacity=0.6 * a, blur=False)
            rounded_rect(frame, rect, rect[3] // 2, _scale(col, a), 1)
            T(frame, text, (cx, y + rect[3] // 2), 15, col, "mm", bold=True, alpha=a)
            y += rect[3] + int(8 * s)

    def draw_cursor(self, frame, glow, gf, now):
        if gf is None or gf.cursor is None:
            return
        s = self.s
        x, y = int(gf.cursor[0]), int(gf.cursor[1])
        if gf.state in ("HOVER", "SELECT"):
            r = int(16 * s)
            cv2.circle(frame, (x, y), r, config.CYAN, 1, cv2.LINE_AA)
            cv2.circle(frame, (x, y), max(2, int(3 * s)), config.WHITE, -1, cv2.LINE_AA)
            if gf.dwell_progress > 0:
                ang = int(360 * gf.dwell_progress)
                cv2.ellipse(frame, (x, y), (r + int(6 * s), r + int(6 * s)), -90, 0, ang,
                            config.VIOLET, max(2, int(3 * s)), cv2.LINE_AA)
                cv2.ellipse(glow, (x, y), (r + int(6 * s), r + int(6 * s)), -90, 0, ang,
                            config.VIOLET, max(5, int(9 * s)), cv2.LINE_AA)
        elif gf.state == "GRAB":
            cv2.circle(frame, (x, y), int(10 * s), config.VIOLET, -1, cv2.LINE_AA)
            cv2.circle(glow, (x, y), int(22 * s), config.VIOLET, -1, cv2.LINE_AA)
        elif gf.pose == "PINCH":
            cv2.circle(frame, (x, y), int(8 * s), config.GREY, 1, cv2.LINE_AA)


def _scale(color, k):
    return tuple(int(c * k) for c in color)
