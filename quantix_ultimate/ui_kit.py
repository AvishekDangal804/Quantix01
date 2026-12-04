"""
QUANTIX ULTIMATE - Stage 8
ui_kit.py - the QUANTIX design system: colours, glass, shadows, widgets, icons.

Every Stage 8 window, the dock and the HUD draw through these helpers so the
whole interface looks consistent.  Text rendering and glass come from the
Stage 7 ui.py (unchanged) so there is one implementation of each.
"""

import math
from dataclasses import dataclass

import cv2
import numpy as np

import config
from ui import TextRenderer, rounded_rect, _round_mask  # noqa: F401  (re-exported)

# ------------------------------------------------------------------ palette (B, G, R)
CYAN = config.CYAN
CYAN_SOFT = config.CYAN_SOFT
BLUE = config.ELECTRIC_BLUE
VIOLET = config.VIOLET
VIOLET_SOFT = config.VIOLET_SOFT
WHITE = config.WHITE
GREY = config.GREY
GREEN = config.GREEN
AMBER = config.AMBER
RED = (90, 80, 255)
INK = getattr(config, "UI_INK", (34, 20, 12))            # key / button fill
INK_HOVER = getattr(config, "UI_INK_HOVER", (70, 44, 22))
EDGE = getattr(config, "UI_EDGE", (120, 85, 40))


def scale(color, k):
    return tuple(int(c * k) for c in color)


def mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


_SHADOWS = {}


def _shadow_mask(w, h, s, strength):
    """Blurred shadow multiplier, computed once per panel size (cached)."""
    key = (w, h, round(s, 3), strength)
    if key not in _SHADOWS:
        pad = int(14 * s)
        m = np.zeros((h + 2 * pad, w + 2 * pad), np.uint8)
        cv2.rectangle(m, (pad, pad), (pad + w, pad + h), 255, -1)
        m = cv2.GaussianBlur(m, (0, 0), max(2.0, 9 * s))
        mul = 255.0 * (1.0 - (m.astype(np.float32) / 255.0) * strength)
        _SHADOWS[key] = cv2.merge([mul.astype(np.uint8)] * 3)
        if len(_SHADOWS) > 64:
            _SHADOWS.pop(next(iter(_SHADOWS)))
    return _SHADOWS[key]


def shadow(frame, rect, r, s=1.0, strength=0.55, offset=10):
    """Soft dark shadow under a floating panel."""
    x, y, w, h = [int(v) for v in rect]
    pad = int(14 * s)
    oy = int(offset * s)
    mask = _shadow_mask(w, h, s, strength)
    X0, Y0 = x - pad, y - pad + oy                 # where the mask's corner lands
    H, W = frame.shape[:2]
    x0, y0 = max(X0, 0), max(Y0, 0)
    x1, y1 = min(X0 + mask.shape[1], W), min(Y0 + mask.shape[0], H)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    roi = frame[y0:y1, x0:x1]
    m = mask[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
    cv2.multiply(roi, m, dst=roi, scale=1 / 255.0)


def glass(frame, rect, r, tint=None, opacity=0.62, blur=True):
    """Frosted glass panel (fast version for Stage 8): blur behind, tint, round corners."""
    tint = config.PANEL_TINT if tint is None else tint
    x, y, w, h = [int(v) for v in rect]
    H, W = frame.shape[:2]
    if x < 0 or y < 0 or x + w > W or y + h > H or w < 4 or h < 4:
        return
    roi = frame[y:y + h, x:x + w]
    if blur:
        half = cv2.resize(roi, (max(1, w // 2), max(1, h // 2)), interpolation=cv2.INTER_LINEAR)
        small = cv2.resize(half, (max(1, w // 6), max(1, h // 6)), interpolation=cv2.INTER_LINEAR)
        src = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        src = roi
    tint_img = np.empty_like(roi)
    tint_img[:] = tint
    tinted = cv2.addWeighted(src, 1 - opacity, tint_img, opacity, 0)
    rr = max(1, min(int(r), w // 2, h // 2))
    m = _round_mask(w, h, rr)
    # rounded corners: blend only the four corner squares, copy the rest
    corners = [(slice(0, rr), slice(0, rr)), (slice(0, rr), slice(w - rr, w)),
               (slice(h - rr, h), slice(0, rr)), (slice(h - rr, h), slice(w - rr, w))]
    saved = [roi[c].astype(np.float32) for c in corners]
    roi[:] = tinted
    for c, old in zip(corners, saved):
        mm = m[c]
        roi[c] = (old * (1 - mm) + tinted[c].astype(np.float32) * mm).astype(np.uint8)


# ------------------------------------------------------------------ widgets
@dataclass
class Widget:
    id: str
    rect: tuple            # local x, y, w, h (pixels, already scaled)
    label: str = ""
    kind: str = "button"   # button | toggle | key | card | swatch | cycle
    sub: str = ""
    dwell: float = None    # seconds; None = default dwell
    color: tuple = None    # swatch colour / accent
    font: int = 14


def draw_widget(frame, glow, T, wdg, rect, s, hover=False, progress=0.0,
                on=False, flash=0.0, sub=None, accent=None):
    """Generic QUANTIX button. flash: 0..1 activation pulse (1 = just pressed)."""
    x, y, w, h = [int(v) for v in rect]
    accent = accent or CYAN
    r = max(4, int(8 * s))
    fill = mix(INK, INK_HOVER, 1.0 if hover else 0.0)
    if flash > 0:
        fill = mix(fill, scale(accent, 0.55), flash)
    if wdg.kind == "swatch":
        rounded_rect(frame, (x, y, w, h), r, wdg.color, -1)
        edge = WHITE if (on or hover) else scale(wdg.color, 0.6)
        rounded_rect(frame, (x, y, w, h), r, edge, max(1, int((3 if on else 1) * s)))
        if on:
            rounded_rect(glow, (x, y, w, h), r, wdg.color, max(3, int(6 * s)))
    else:
        rounded_rect(frame, (x, y, w, h), r, fill, -1)
        edge = accent if hover else (VIOLET if on else EDGE)
        rounded_rect(frame, (x, y, w, h), r, edge, 1)
        if hover or on or flash > 0:
            rounded_rect(glow, (x, y, w, h), r, VIOLET if (on and not hover) else accent,
                         max(2, int(5 * s)))
        label = wdg.label
        if wdg.kind in ("key",):
            T(frame, label, (x + w // 2, y + h // 2), wdg.font, WHITE, "mm", bold=True)
        elif wdg.kind == "toggle":
            T(frame, label, (x + int(10 * s), y + h // 2), wdg.font, WHITE, "lm", bold=True)
            pw, ph = int(30 * s), int(14 * s)
            px, py = x + w - pw - int(10 * s), y + (h - ph) // 2
            rounded_rect(frame, (px, py, pw, ph), ph // 2, VIOLET if on else GREY,
                         -1 if on else 1)
            knob = (px + (pw - ph // 2 - 2 if on else ph // 2 + 1), py + ph // 2)
            cv2.circle(frame, knob, max(2, ph // 2 - 2), WHITE, -1, cv2.LINE_AA)
        elif wdg.kind == "cycle":
            T(frame, label, (x + int(10 * s), y + h // 2), wdg.font, WHITE, "lm", bold=True)
            T(frame, sub or wdg.sub, (x + w - int(10 * s), y + h // 2), 12, VIOLET, "rm",
              bold=True)
        else:
            if sub or wdg.sub:
                T(frame, label, (x + w // 2, y + h // 2 - int(7 * s)), wdg.font, WHITE, "mm",
                  bold=True)
                T(frame, sub or wdg.sub, (x + w // 2, y + h // 2 + int(10 * s)), 10, GREY, "mm")
            else:
                T(frame, label, (x + w // 2, y + h // 2), wdg.font, WHITE, "mm", bold=True)

    if progress > 0:
        y0 = y + h - max(2, int(3 * s))
        x1 = x + int(6 * s) + int((w - 12 * s) * progress)
        cv2.line(frame, (x + int(6 * s), y0), (x1, y0), VIOLET, max(2, int(3 * s)), cv2.LINE_AA)
        cv2.line(glow, (x + int(6 * s), y0), (x1, y0), VIOLET, max(4, int(8 * s)), cv2.LINE_AA)


# ------------------------------------------------------------------ icons (line glyphs)
def icon(frame, name, center, size, color, now=0.0, thickness=1):
    """Simple line icons for the dock and window titles."""
    cx, cy = int(center[0]), int(center[1])
    r = int(size)
    t = max(1, thickness)
    L = cv2.LINE_AA
    if name == "objects":
        a = r * 0.55
        pts = [(-a, -a * 0.4), (0, -a), (a, -a * 0.4), (a, a * 0.5), (0, a), (-a, a * 0.5)]
        p = [(int(cx + px), int(cy + py)) for px, py in pts]
        for i in range(6):
            cv2.line(frame, p[i], p[(i + 1) % 6], color, t, L)
        cv2.line(frame, p[0], (cx, int(cy - a * 0.1)), color, t, L)
        cv2.line(frame, p[2], (cx, int(cy - a * 0.1)), color, t, L)
        cv2.line(frame, (cx, int(cy - a * 0.1)), p[4], color, t, L)
    elif name == "keyboard":
        w, h = int(r * 1.5), int(r * 0.95)
        rounded_rect(frame, (cx - w // 2, cy - h // 2, w, h), max(2, r // 6), color, t)
        for row in range(2):
            for col in range(4):
                kx = cx - w // 2 + int(w * (0.2 + col * 0.2))
                ky = cy - h // 2 + int(h * (0.33 + row * 0.3))
                cv2.circle(frame, (kx, ky), max(1, r // 10), color, -1, L)
        cv2.line(frame, (cx - w // 4, cy + h // 2 - max(3, r // 4)),
                 (cx + w // 4, cy + h // 2 - max(3, r // 4)), color, t, L)
    elif name == "notes":
        w, h = int(r * 1.1), int(r * 1.4)
        rounded_rect(frame, (cx - w // 2, cy - h // 2, w, h), max(2, r // 6), color, t)
        for i in range(3):
            yy = cy - h // 4 + i * h // 4
            cv2.line(frame, (cx - w // 3, yy), (cx + (w // 3 if i < 2 else 0), yy), color, t, L)
    elif name == "draw":
        cv2.line(frame, (cx - r // 2, cy + r // 2), (cx + r // 2, cy - r // 2), color, t + 1, L)
        cv2.circle(frame, (cx - r // 2, cy + r // 2), max(2, r // 6), color, -1, L)
        cv2.ellipse(frame, (cx, cy), (r, int(r * 0.7)), -20, 200, 340, color, t, L)
    elif name == "calc":
        w, h = int(r * 1.1), int(r * 1.4)
        rounded_rect(frame, (cx - w // 2, cy - h // 2, w, h), max(2, r // 6), color, t)
        cv2.rectangle(frame, (cx - w // 3, cy - h // 3), (cx + w // 3, cy - h // 8), color, t)
        for row in range(2):
            for col in range(3):
                cv2.circle(frame, (cx - w // 3 + col * w // 3, cy + h // 8 + row * h // 5),
                           max(1, r // 10), color, -1, L)
    elif name == "system":
        cv2.circle(frame, (cx, cy), int(r * 0.45), color, t, L)
        for i in range(8):
            a = i * math.pi / 4 + now * 0.5
            p1 = (int(cx + math.cos(a) * r * 0.6), int(cy + math.sin(a) * r * 0.6))
            p2 = (int(cx + math.cos(a) * r * 0.85), int(cy + math.sin(a) * r * 0.85))
            cv2.line(frame, p1, p2, color, t + 1, L)
    elif name == "close":
        d = int(r * 0.5)
        cv2.line(frame, (cx - d, cy - d), (cx + d, cy + d), color, t, L)
        cv2.line(frame, (cx - d, cy + d), (cx + d, cy - d), color, t, L)
    else:
        cv2.circle(frame, (cx, cy), int(r * 0.5), color, t, L)
