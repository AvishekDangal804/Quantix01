"""
QUANTIX ULTIMATE - Stage 10 NEXUS
nexus_hud.py - gesture tutorial screen, PC LINK overlay, voice status strip.
"""

import math

import cv2
import numpy as np

import ui_kit as K

TUTORIAL = [
    ("INTERFACE", [
        ("POINT", "move the cursor, hold still to select"),
        ("PINCH", "click, grab objects, draw"),
        ("FIST + MOVE", "rotate a 3D object"),
        ("V-SIGN + MOVE", "zoom a 3D object"),
        ("FAST SWIPE", "next window"),
    ]),
    ("IRON PROTOCOL", [
        ("OPEN PALM", "summon the energy core"),
        ("PINCH HOLD, RELEASE + FLICK", "energy pulse"),
        ("FAST THROW / PUSH", "launch the core"),
        ("TWO OPEN PALMS", "Aegis shield"),
        ("WINK ONE EYE", "visor scan"),
    ]),
    ("NEXUS  (NEW)", [
        ("BOTH PALMS, PUSH FORWARD", "dragon flame (fire)"),
        ("FIST, THEN PUNCH OPEN", "repulsor blast"),
        ("BOTH HANDS + HOLOGRAM", "scale / rotate / move it"),
        ("KEY P  or  F8", "PC LINK: hand = real mouse"),
        ("PC LINK: PINCH / THUMB+MIDDLE", "click, drag / right click"),
        ("PC LINK: V-SIGN / 3 FINGERS", "scroll / task view"),
        ("PC LINK: FIST 1.5 s", "leave PC LINK"),
    ]),
]
VOICE_EXAMPLES = ["QUANTIX SHIELD", "QUANTIX DRAGON FIRE", "QUANTIX FREEZE TIME", "QUANTIX BLAST",
                  "QUANTIX OPEN DRAW", "QUANTIX MOUSE ON", "QUANTIX VOLUME UP", "QUANTIX SCREENSHOT"]
KEYS = "KEYS:  J room  Y gravity  Z particles  X fire   B blast   G hologram   T freeze   P PC LINK   N voice   U tutorial   S screenshot"


def draw_tutorial(frame, T, s, now, t_on, voice_status):
    h, w = frame.shape[:2]
    a = min(1.0, (now - t_on) / 0.25)
    pw, ph = int(1120 * s), int(560 * s)
    x0, y0 = (w - pw) // 2, (h - ph) // 2 + int(10 * s)
    dark = frame.copy()
    dark[:] = (dark * 0.35).astype(np.uint8)
    cv2.addWeighted(dark, a, frame, 1 - a, 0, dst=frame)
    rect = (x0, y0, pw, ph)
    K.glass(frame, rect, int(18 * s), opacity=0.8 * a, blur=False)
    K.rounded_rect(frame, rect, int(18 * s), K.CYAN_SOFT, 1)
    T(frame, "QUANTIX // GESTURE GUIDE", (w // 2, y0 + int(30 * s)), 20, K.CYAN, "mm", bold=True,
      spacing=5, alpha=a)
    colw = (pw - int(60 * s)) // 3
    for i, (title, rows) in enumerate(TUTORIAL):
        cx = x0 + int(30 * s) + i * colw
        y = y0 + int(70 * s)
        T(frame, title, (cx, y), 13, K.VIOLET, "lt", bold=True, spacing=3, alpha=a)
        cv2.line(frame, (cx, y + int(24 * s)), (cx + colw - int(24 * s), y + int(24 * s)),
                 K.scale(K.CYAN_SOFT, a), 1, cv2.LINE_AA)
        y += int(38 * s)
        for g, what in rows:
            T(frame, g, (cx, y), 11, K.CYAN, "lt", bold=True, alpha=a)
            T(frame, what, (cx, y + int(17 * s)), 11, K.WHITE, "lt", alpha=a)
            y += int(48 * s)
    vy = y0 + ph - int(92 * s)
    T(frame, f"VOICE ({voice_status})  -  say:", (x0 + int(30 * s), vy), 11, K.VIOLET, "lt", bold=True, alpha=a)
    line = "   ".join(f'"{v}"' for v in VOICE_EXAMPLES[:4])
    T(frame, line, (x0 + int(30 * s), vy + int(20 * s)), 11, K.WHITE, "lt", alpha=a)
    line = "   ".join(f'"{v}"' for v in VOICE_EXAMPLES[4:])
    T(frame, line, (x0 + int(30 * s), vy + int(38 * s)), 11, K.WHITE, "lt", alpha=a)
    T(frame, KEYS + "      (U or say \"QUANTIX HELP\" to close)", (w // 2, y0 + ph - int(16 * s)), 10,
      K.GREY, "mm", alpha=a)


def draw_pc_link(frame, glow, T, s, pc, gf, now):
    """Overlay while the hand drives the real mouse."""
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = pc.box_px(w, h)
    # active area
    col = K.GREEN if pc.status in ("POINT", "DRAG", "SCROLL") else K.AMBER
    for (px, py, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        L = int(28 * s)
        cv2.line(frame, (px, py), (px + dx * L, py), col, max(1, int(2 * s)), cv2.LINE_AA)
        cv2.line(frame, (px, py), (px, py + dy * L), col, max(1, int(2 * s)), cv2.LINE_AA)
        cv2.line(glow, (px, py), (px + dx * L, py), col, max(3, int(6 * s)), cv2.LINE_AA)
        cv2.line(glow, (px, py), (px, py + dy * L), col, max(3, int(6 * s)), cv2.LINE_AA)
    # mini screen map with the real cursor
    mw, mh = int(200 * s), int(200 * s * pc.sh / max(pc.sw, 1))
    mx, my = w - mw - int(20 * s), int(110 * s)
    K.glass(frame, (mx, my, mw, mh), int(8 * s), opacity=0.7, blur=False)
    K.rounded_rect(frame, (mx, my, mw, mh), int(8 * s), K.CYAN_SOFT, 1)
    if pc.pos is not None:
        cx = int(mx + pc.pos[0] / max(pc.sw, 1) * mw)
        cy = int(my + pc.pos[1] / max(pc.sh, 1) * mh)
        cv2.circle(glow, (cx, cy), int(8 * s), K.VIOLET if pc.down else K.CYAN, -1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), max(2, int(3 * s)), K.WHITE, -1, cv2.LINE_AA)
    T(frame, f"SCREEN {pc.sw}x{pc.sh}", (mx, my - int(6 * s)), 9, K.GREY, "lb")
    # banner
    pulse = 0.65 + 0.35 * math.sin(now * 4)
    text = "PC LINK ACTIVE" if pc.real else "PC LINK (DRY RUN - NOT WINDOWS)"
    T(frame, text, (w // 2, h - int(100 * s)), 18, K.scale(K.GREEN, pulse), "mm", bold=True, spacing=5)
    T(frame, pc.status, (w // 2, h - int(76 * s)), 13, K.CYAN, "mm", bold=True, spacing=2)
    T(frame, "PINCH click / drag    THUMB+MIDDLE right click    V-SIGN hold up/down scroll    "
             "3 FINGERS flick task view / desktop", (w // 2, h - int(30 * s)), 10, K.WHITE, "mm", spacing=1)
    T(frame, "THUMB+PINKY up/down volume    SWIPE switch window    FIST 1.5 s or F8 = exit",
      (w // 2, h - int(14 * s)), 10, K.GREY, "mm", spacing=1)
    if gf is not None and gf.pts is not None:
        tip = gf.pts[8]
        c = (int(tip[0]), int(tip[1]))
        r = int((14 if pc.down else 20) * s)
        cv2.circle(frame, c, r, K.VIOLET if pc.down else K.GREEN, max(1, int(2 * s)), cv2.LINE_AA)
        cv2.circle(glow, c, r, K.VIOLET if pc.down else K.GREEN, max(3, int(6 * s)), cv2.LINE_AA)


def draw_voice_strip(frame, T, s, voice, now, top_h):
    """Small chip under the top bar: voice state + last command heard."""
    if voice is None:
        return
    listening = voice.status == "LISTENING"
    col = K.GREEN if listening else K.GREY
    w = frame.shape[1]
    x, y = w - int(24 * s), top_h + int(12 * s)
    dot = 0.5 + 0.5 * math.sin(now * 5) if listening else 1.0
    label = f"VOICE {voice.status}" + ("  -  NO WAKE WORD" if getattr(voice, "listening_mode", False) else "")
    lw, _ = T.size(label, 10, bold=True, spacing=1.5)
    cv2.circle(frame, (x - lw - int(10 * s), y + int(7 * s)), max(2, int(4 * s)), K.scale(col, dot), -1, cv2.LINE_AA)
    T(frame, label, (x, y), 10, col, "rt", bold=True, spacing=1.5)
    if voice.last_heard and now - voice.last_heard_t < 2.5:
        a = min(1.0, (2.5 - (now - voice.last_heard_t)) / 0.5)
        T(frame, f'"{voice.last_heard}"', (x, y + int(18 * s)), 13, K.CYAN, "rt", bold=True, alpha=a)
