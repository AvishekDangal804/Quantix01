"""
QUANTIX ULTIMATE - Stage 7
self_test.py - checks that run WITHOUT a webcam.

    python self_test.py

Checks: module imports, model path, MediaPipe model loading, and the gesture
state machine using synthetic (computer-generated) hand poses.
Synthetic hands are only a logic test; real-hand behaviour must be checked
with your webcam.
"""

import math
import sys
import traceback

import numpy as np

import config

W, H = 1280, 720
RESULTS = []

# The logic tests were written for the classic start-up layout (Objects window open,
# particles / scan lines / environment on). Stage 12's calm "glass" theme starts with
# almost nothing visible, so the tests restore those start toggles; colours stay as set.
ART_DEFAULTS = {k: getattr(config, k) for k in ("START_WINDOWS", "START_PARTICLES", "START_TRAILS",
                "START_SCANLINES", "START_GESTURE_TAG", "START_HINTS", "ENV_ENABLED")}
config.START_WINDOWS = ["objects"]
config.START_PARTICLES = config.START_TRAILS = config.START_SCANLINES = True
config.START_GESTURE_TAG = config.START_HINTS = config.ENV_ENABLED = True


def check(name, fn):
    try:
        detail = fn()
        RESULTS.append((True, name, detail or ""))
    except Exception as exc:  # noqa: BLE001
        RESULTS.append((False, name, f"{type(exc).__name__}: {exc}"))
        traceback.print_exc()


# ------------------------------------------------------------------ synthetic hands
def make_hand(pose="open", cx=0.5, cy=0.72):
    """21 normalised landmarks for a palm facing the camera."""
    seg = 0.045
    p = np.zeros((21, 3))
    p[0] = [cx, cy, 0]
    mcp_x = {"index": -0.035, "middle": -0.012, "ring": 0.012, "pinky": 0.035}
    base = {"index": 5, "middle": 9, "ring": 13, "pinky": 17}
    ext = {
        "open": {"index", "middle", "ring", "pinky"},
        "point": {"index"},
        "vsign": {"index", "middle"},
        "fist": set(),
        "pinch": {"middle", "ring", "pinky"},
        "three": {"index", "middle", "ring"},
        "shaka": {"pinky"},
        "midpinch": {"index", "ring", "pinky"},
    }[pose]
    for f, b in base.items():
        mcp = np.array([cx + mcp_x[f], cy - 0.16, 0.0])
        p[b] = mcp
        if f in ext:
            p[b + 1] = mcp + [0, -seg, 0]
            p[b + 2] = mcp + [0, -2 * seg, 0]
            p[b + 3] = mcp + [0, -3 * seg, 0]
        else:                                  # curled into the palm
            p[b + 1] = mcp + [0, -seg, -0.02]
            p[b + 2] = mcp + [0, -seg, -0.06]
            p[b + 3] = mcp + [0, -0.005, -0.06]
    # thumb
    p[1] = [cx - 0.05, cy - 0.03, 0]
    p[2] = [cx - 0.08, cy - 0.07, 0]
    p[3] = [cx - 0.095, cy - 0.11, 0]
    p[4] = [cx - 0.105, cy - 0.15, 0]
    if pose == "pinch":
        # index bent forward, thumb tip touching index tip
        m = p[5]
        p[6] = m + [0, -seg, -0.01]
        p[7] = m + [-0.01, -1.6 * seg, -0.035]
        p[8] = m + [-0.025, -1.8 * seg, -0.06]
        p[3] = [cx - 0.075, cy - 0.17, -0.03]
        p[4] = p[8] + [-0.004, 0.004, 0]
    if pose == "midpinch":
        # middle finger bent forward, thumb tip touching the middle tip
        m = p[9]
        p[10] = m + [0, -seg, -0.01]
        p[11] = m + [-0.01, -1.6 * seg, -0.035]
        p[12] = m + [-0.02, -1.8 * seg, -0.06]
        p[3] = [cx - 0.06, cy - 0.17, -0.03]
        p[4] = p[12] + [-0.004, 0.004, 0]
    return p


def run_sequence(engine, frames, start_t=0.0, dt=1 / 30, hit_test=None):
    """frames: list of landmark arrays (or None). Returns list of GestureFrame."""
    out = []
    t = start_t
    for lm in frames:
        out.append(engine.update(lm, now=t, hit_test=hit_test))
        t += dt
    return out, t


# ------------------------------------------------------------------ checks
def t_imports():
    import camera, tracker, gestures, scene, ui, fx, main  # noqa: F401,E401
    return "config, camera, tracker, gestures, scene, ui, fx, main"


def t_model_path():
    if not config.MODEL_PATH.exists():
        raise FileNotFoundError(str(config.MODEL_PATH))
    return f"{config.MODEL_PATH} ({config.MODEL_PATH.stat().st_size:,} bytes)"


def t_model_load():
    import tracker
    tr = tracker.HandTracker()
    blank = np.zeros((H, W, 3), np.uint8)
    hands = tr.detect(blank, 0)
    hands2 = tr.detect(blank, 0)             # same timestamp must not crash
    tr.close()
    return f"model loads, blank image -> {len(hands)} hands, repeated timestamp OK ({len(hands2)})"


def t_poses():
    from gestures import GestureEngine
    expected = {"open": "OPEN", "point": "POINT", "vsign": "V-SIGN",
                "fist": "FIST", "pinch": "PINCH"}
    got = {}
    for name, want in expected.items():
        eng = GestureEngine(W, H)
        frames, _ = run_sequence(eng, [make_hand(name)] * 8)
        got[name] = frames[-1].pose
        if frames[-1].pose != want:
            raise AssertionError(f"{name}: expected {want}, got {frames[-1].pose}")
    return ", ".join(f"{k}->{v}" for k, v in got.items())


def t_debounce():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    run_sequence(eng, [make_hand("open")] * 6)
    # a single odd frame must not change the pose
    frames, _ = run_sequence(eng, [make_hand("fist")] + [make_hand("open")] * 3, start_t=1)
    if any(f.pose == "FIST" for f in frames):
        raise AssertionError("1-frame fist changed the pose")
    frames, _ = run_sequence(eng, [make_hand("fist")] * 4, start_t=2)
    if frames[-1].pose != "FIST":
        raise AssertionError("held fist was not accepted")
    return f"1-frame glitch ignored, held pose accepted after {config.POSE_ENTER_FRAMES} frames"


def t_idle_no_motion():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    seq = [make_hand("open", cx=0.5 + 0.002 * np.sin(i)) for i in range(60)]
    frames, _ = run_sequence(eng, seq)
    moving = [e for f in frames for e in f.events if e[0] in ("grab_move", "rotate", "zoom")]
    if moving:
        raise AssertionError(f"idle hand produced {moving[:3]}")
    return "60 frames of a slightly moving open hand -> 0 move/rotate/zoom events"


def t_dwell_select():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    hit = lambda x, y: ("ui", "btn_test")  # noqa: E731
    frames, _ = run_sequence(eng, [make_hand("point")] * 45, hit_test=hit)
    states = {f.state for f in frames}
    selects = [e for f in frames for e in f.events if e[0] == "select"]
    if len(selects) != 1:
        raise AssertionError(f"expected 1 select, got {len(selects)}")
    if "SELECT" not in states:
        raise AssertionError("SELECT state never shown")
    return f"1 select after {config.DWELL_TIME}s dwell, states {sorted(states)}"


def t_grab_cycle():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    hit = lambda x, y: ("obj", 1)  # noqa: E731
    seq = [make_hand("open")] * 5
    seq += [make_hand("pinch", cx=0.5 + 0.004 * i) for i in range(20)]
    seq += [make_hand("open")] * 8
    frames, _ = run_sequence(eng, seq, hit_test=hit)
    names = [e[0] for f in frames for e in f.events]
    for need in ("grab_start", "grab_move", "grab_end"):
        if need not in names:
            raise AssertionError(f"missing {need}")
    if names.count("grab_start") != 1 or names.count("grab_end") != 1:
        raise AssertionError(f"grab started/ended more than once: {names.count('grab_start')}/{names.count('grab_end')}")
    return "IDLE -> GRAB -> moves -> release -> IDLE, one start and one end"


def t_pinch_empty_space():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    frames, _ = run_sequence(eng, [make_hand("pinch")] * 15, hit_test=lambda x, y: None)
    names = [e[0] for f in frames for e in f.events]
    if "grab_start" in names or "grab_move" in names:
        raise AssertionError("pinching empty space grabbed something")
    return "pinch away from objects does nothing"


def t_rotate_zoom():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    seq = [make_hand("fist", cx=0.4 + 0.006 * i) for i in range(25)]
    frames, t = run_sequence(eng, seq)
    rot = [e for f in frames for e in f.events if e[0] == "rotate"]
    zoom_in_rot = [e for f in frames for e in f.events if e[0] == "zoom"]
    seq = [make_hand("vsign", cy=0.8 - 0.006 * i) for i in range(25)]
    frames, _ = run_sequence(eng, seq, start_t=t + 0.1)
    zoom = [e for f in frames for e in f.events if e[0] == "zoom"]
    rot_in_zoom = [e for f in frames for e in f.events if e[0] == "rotate"]
    if not rot or zoom_in_rot:
        raise AssertionError("fist must rotate and never zoom")
    if not zoom or rot_in_zoom:
        raise AssertionError("V-sign must zoom and never rotate")
    if any(e[1]["amount"] <= 0 for e in zoom):
        raise AssertionError("moving V-sign up must zoom in")
    return f"fist -> {len(rot)} rotate events, V-sign up -> {len(zoom)} zoom-in events, no crossover"


def t_swipe():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    run_sequence(eng, [make_hand("open", cx=0.7)] * 6)
    seq = [make_hand("open", cx=0.7 - 0.03 * i) for i in range(10)]
    frames, _ = run_sequence(eng, seq, start_t=1)
    sw = [e for f in frames for e in f.events if e[0] == "swipe"]
    if len(sw) != 1 or sw[0][1]["direction"] != -1:
        raise AssertionError(f"expected one left swipe, got {sw}")
    return "fast left move of an open hand -> exactly one swipe (-1)"


def t_hand_lost():
    from gestures import GestureEngine
    eng = GestureEngine(W, H)
    hit = lambda x, y: ("obj", 1)  # noqa: E731
    _, t = run_sequence(eng, [make_hand("open")] * 4 + [make_hand("pinch")] * 6, hit_test=hit)
    frames, t = run_sequence(eng, [None] * 5, start_t=t)        # 0.17 s dropout
    if frames[-1].tracking != "HOLD" or frames[-1].state != "GRAB":
        raise AssertionError("short dropout should hold the grab")
    if any(e for f in frames for e in f.events):
        raise AssertionError("dropout produced events")
    frames, _ = run_sequence(eng, [None] * 20, start_t=t)
    names = [e[0] for f in frames for e in f.events]
    if "grab_end" not in names or frames[-1].state != "IDLE":
        raise AssertionError("long loss must release the grab")
    return f"dropout < {config.HAND_LOST_GRACE}s holds still; longer loss releases"


def t_one_euro():
    from gestures import OneEuroFilter
    rng = np.random.default_rng(1)
    f = OneEuroFilter()
    raw = 500 + rng.normal(0, 3, 120)
    out = [f(np.array([x]), i / 30)[0] for i, x in enumerate(raw)]
    jitter_in = np.std(np.diff(raw[30:]))
    jitter_out = np.std(np.diff(out[30:]))
    if jitter_out > jitter_in * 0.5:
        raise AssertionError(f"filter too weak: {jitter_in:.2f} -> {jitter_out:.2f}")
    return f"synthetic 3 px jitter: frame-to-frame std {jitter_in:.2f} -> {jitter_out:.2f} px"


def t_render():
    """Builds one full frame offline (no camera) to check drawing code."""
    import main
    app = main.App(test_mode=True, frame_size=(W, H))
    frame = np.full((H, W, 3), 60, np.uint8)
    out = None
    for i in range(10):
        out = app.process(frame, make_hand("point", cx=0.2, cy=0.75), now=i / 30)
    if out is None or out.shape != (H, W, 3):
        raise AssertionError("render failed")
    return f"full frame rendered {out.shape[1]}x{out.shape[0]}"



# ====================================================================== Stage 8
class Sim:
    """Drives the Stage 8 App with synthetic hands (no camera, no boot screen)."""

    def __init__(self, energy=False):
        import main
        self.main = main
        self.app = main.App(test_mode=True, frame_size=(W, H), boot=False, camera_info="test")
        self.app.settings["tog_energy"] = energy     # Stage 8 tests run with the energy core off
        self.t = 0.0
        self.bg = np.full((H, W, 3), 70, np.uint8)

    def step(self, lm, n=1, second=None):
        out = None
        for _ in range(n):
            out = self.app.process(self.bg, lm, self.t, second=second)
            self.t += 1 / 30
        return out

    def point(self, x, y, sec):
        self.step(make_hand("point", cx=x / W + 0.035, cy=y / H + 0.16 + 3 * 0.045), int(sec * 30))

    def pinch_at(self, x, y):
        h = make_hand("pinch")
        pp = (h[4] + h[8]) / 2
        return make_hand("pinch", cx=0.5 + (x / W - pp[0]), cy=0.72 + (y / H - pp[1]))

    def rest(self, n=8):
        self.step(make_hand("open", cx=0.5, cy=0.95), n)

    def dock(self, wid):
        i = [e[0] for e in self.main.DOCK_ENTRIES].index(wid)
        x, y, w, h = self.app.dock._cell_rect(i)
        return x + w / 2, y + h / 2

    def widget(self, wid, widget_id):
        win = self.app.wm.windows[wid]
        self.app.wm.focus(wid)
        x, y, w, h = win.rect(self.t)
        for wd in win.app.widgets:
            if wd.id == widget_id:
                a, b, c, d = wd.rect
                return x + win.pad + a + c / 2, y + win.title_h + b + d / 2
        raise KeyError(widget_id)

    def use(self, wid, widget_id, sec=1.0):
        self.point(*self.widget(wid, widget_id), sec)
        self.rest(4)


def t8_imports():
    import ui_kit, windows, dock, hud, boot, sound, apps  # noqa: F401,E401
    import main_stage7  # noqa: F401
    return "ui_kit, windows, dock, hud, boot, sound, apps (6 apps), main_stage7"


def t8_keyboard():
    sim = Sim()
    sim.rest()
    sim.point(*sim.dock("keyboard"), 1.2)
    sim.rest(12)
    if not sim.app.wm.is_open("keyboard"):
        raise AssertionError("dock did not open the keyboard")
    for k in "HI":
        sim.use("keyboard", f"k_{k}", 0.9)
    sim.use("keyboard", "k_A", 3.0)                       # held 3 s -> one letter
    for _ in range(2):                                    # pinch-click twice -> "ll"
        x, y = sim.widget("keyboard", "k_L")
        sim.point(x, y, 0.2)
        sim.step(sim.pinch_at(x, y + 12), 8)
        sim.point(x + 400, y - 200, 0.2)
    for k in ("CAPS", "SPACE", "Q", "BKSP", "X", "ENTER", "1"):
        sim.use("keyboard", f"k_{k}", 0.9)
    got = sim.app.text.text
    if got != "hiall X\n1":
        raise AssertionError(f"typed {got!r}, expected 'hiall X\\n1'")
    return "dwell keys, pinch-click, no repeat while holding, CAPS/SPACE/DEL/ENTER -> 'hiall X\\n1'"


def t8_calculator():
    from apps import CalcApp, safe_eval
    c = CalcApp(1.0)
    for k in ["1", "2", "+", "3", "×", "2", "="]:
        c.press(k)
    if c.expr != "18":
        raise AssertionError(f"12+3x2 gave {c.expr}")
    for k in ["C", "7", "÷", "0", "="]:
        c.press(k)
    if c.result != "ERROR":
        raise AssertionError("division by zero not caught")
    try:
        safe_eval("__import__('os').getcwd()")
        raise AssertionError("unsafe expression was evaluated")
    except ValueError:
        pass
    return "12+3x2 = 18, 7/0 -> ERROR, code injection rejected"


def t8_windows():
    sim = Sim()
    wm = sim.app.wm
    sim.rest()
    sim.point(*sim.dock("calc"), 1.2)
    sim.rest(12)
    win = wm.windows["calc"]
    x, y, w, h = win.rect(sim.t)
    sim.point(x + w - win.title_h / 2, y + win.title_h / 2, 1.2)    # close button
    sim.rest(12)
    if wm.is_open("calc"):
        raise AssertionError("close button did not close")
    win = wm.windows["objects"]
    x0 = win.x
    x, y, w, h = win.rect(sim.t)
    tx, ty = x + w / 2 - 60, y + win.title_h / 2
    sim.step(sim.pinch_at(tx, ty), 6)
    for i in range(25):
        sim.step(sim.pinch_at(tx + i * 6, ty + i * 3))
    sim.rest(8)
    if win.x - x0 < 60:
        raise AssertionError(f"window not dragged ({x0:.0f} -> {win.x:.0f})")
    wm.open("notes", sim.t)
    sim.rest(12)
    f0 = wm.focused
    sim.step(None, 15)
    sim.step(make_hand("open", cx=0.85, cy=0.95), 40)
    for i in range(10):
        sim.step(make_hand("open", cx=0.85 - 0.03 * i, cy=0.95))
    if wm.focused == f0:
        raise AssertionError("swipe did not change the focused window")
    return f"dock open, close button, title-bar drag ({x0:.0f}->{win.x:.0f} px), swipe {f0}->{wm.focused}"


def t8_draw():
    sim = Sim()
    wm = sim.app.wm
    wm.open("draw", -1)
    sim.rest(10)
    d = wm.windows["draw"].app
    sim.use("draw", "c_violet", 1.1)
    win = wm.windows["draw"]
    x, y, w, h = win.rect(sim.t)
    cx, cy = x + win.pad + 60, y + win.title_h + 60
    sim.step(sim.pinch_at(cx, cy), 6)
    for i in range(30):
        sim.step(sim.pinch_at(cx + i * 8, cy + 40 * np.sin(i / 5)))
    sim.rest(6)
    if not d.canvas.any() or d.color_name != "violet":
        raise AssertionError("pinch did not draw (or colour not set)")
    sim.use("draw", "undo", 1.1)
    if d.canvas.any():
        raise AssertionError("undo failed")
    return "colour select, pinch-draw stroke, undo"


def t8_system():
    sim = Sim()
    wm = sim.app.wm
    wm.open("system", -1)
    sim.rest(10)
    st = sim.app.settings
    sim.use("system", "tog_particles", 1.1)
    sim.use("system", "mode", 1.1)
    sim.use("system", "dwell", 1.1)
    ok = (st["tog_particles"] is False and st["mode"] == "clean" and st["tog_clean"]
          and abs(config.DWELL_TIME - config.DWELL_PRESETS["SLOW"]) < 1e-9)
    config.DWELL_TIME = config.DWELL_PRESETS["NORMAL"]
    if not ok:
        raise AssertionError(f"settings not applied: {st}")
    return "particles toggle, mode NORMAL->CLEAN, dwell preset NORMAL->SLOW"


def t8_objects():
    sim = Sim()
    sc = sim.app.scene
    n0 = len([o for o in sc.objects if o.dying is None])
    sim.rest()
    sim.use("objects", "new", 1.6)
    n1 = len([o for o in sc.objects if o.dying is None])
    sel = sc.selected
    R0, s0 = sel.R.copy(), sel.tscale
    for i in range(20):
        sim.step(make_hand("fist", cx=0.55 + 0.008 * i, cy=0.9))
    sim.rest(4)
    for i in range(20):
        sim.step(make_hand("vsign", cy=0.95 - 0.006 * i))
    sim.rest(4)
    if n1 != n0 + 1 or np.abs(sel.R - R0).sum() < 0.1 or sel.tscale <= s0:
        raise AssertionError("spawn / rotate / zoom failed")
    sim.use("objects", "delete", 1.6)
    n2 = len([o for o in sc.objects if o.dying is None])
    if n2 != n0:
        raise AssertionError("delete failed")
    return f"spawn ({n0}->{n1}), rotate, zoom ({s0:.2f}->{sel.tscale:.2f}x), delete"


def t8_render():
    import main
    app = main.App(test_mode=True, frame_size=(W, H), boot=True, camera_info="test")
    for wid in app.wm.windows:
        app.wm.open(wid, -1)
    frame = np.full((H, W, 3), 60, np.uint8)
    for i in range(140):                                   # boot sequence + all windows
        out = app.process(frame, make_hand("point", cx=0.5, cy=0.8), now=i / 30)
    for mode in ("normal", "clean", "demo"):
        app.set_mode(mode, 5.0)
        out = app.process(frame, None, now=5.0 + len(mode))
    big = main.App(test_mode=True, frame_size=(1920, 1080), boot=False)
    big.process(np.zeros((1080, 1920, 3), np.uint8), None, 0.0)
    return f"boot sequence, all 6 windows, 3 modes at {out.shape[1]}x{out.shape[0]}, and 1920x1080"



# ====================================================================== Stage 9 (Iron Protocol)
def scale_hand(lm, k):
    lm = lm.copy()
    c = lm[[0, 5, 9, 13, 17], :2].mean(axis=0)
    lm[:, :2] = c + (lm[:, :2] - c) * k
    return lm


def thumb_in(lm):
    """Open hand with the thumb folded across the palm (4 fingers only)."""
    lm = lm.copy()
    c = lm[[0, 5, 9, 13, 17]].mean(axis=0)
    lm[2] = lm[1] + (c - lm[1]) * 0.5 + [0, 0, -0.01]
    lm[3] = c + [0.0, 0.0, -0.02]
    lm[4] = lm[13] + [0.0, 0.03, -0.015]       # tip rests near the ring-finger knuckle
    return lm


def _hover_sim():
    sim = Sim(energy=True)
    sim.step(make_hand("open", cx=0.55, cy=0.8), 45)
    return sim


def t9_five_open():
    from gestures import GestureEngine
    got = {}
    for name, lm in [("open", make_hand("open")), ("thumb folded", thumb_in(make_hand("open"))),
                     ("point", make_hand("point")), ("fist", make_hand("fist")), ("pinch", make_hand("pinch"))]:
        eng = GestureEngine(W, H)
        frames, _ = run_sequence(eng, [lm] * 8)
        got[name] = frames[-1].five_open
    if got != {"open": True, "thumb folded": False, "point": False, "fist": False, "pinch": False}:
        raise AssertionError(str(got))
    return "open palm = True; thumb folded / point / fist / pinch = False"


def t9_summon_once():
    sim = Sim(energy=True)
    en = sim.app.energy
    sim.step(make_hand("open", cx=0.55, cy=0.8), 45)
    if en.state != "HOVER" or en.stats["summons"] != 1:
        raise AssertionError(f"state {en.state}, summons {en.stats['summons']}")
    sim.step(make_hand("open", cx=0.55, cy=0.8), 90)
    if en.stats["summons"] != 1:
        raise AssertionError("summoned again while the palm stayed open")
    return "summoned after the hold, still 1 summon after 3 more seconds of open palm"


def t9_no_summon_when_moving_or_thumb_in():
    sim = Sim(energy=True)
    en = sim.app.energy
    sim.step(thumb_in(make_hand("open", cx=0.5, cy=0.8)), 45)
    a = en.stats["summons"]
    for i in range(40):                                   # sweeping hand, ~4.6 palm/s
        sim.step(make_hand("open", cx=0.3 + 0.012 * i * (1 if (i // 20) % 2 == 0 else -1), cy=0.8))
    if a != 0 or en.stats["summons"] != 0:
        raise AssertionError(f"summons {a}/{en.stats['summons']}")
    return "four-finger hand and a moving open hand do not summon"


def t9_follow_smooth():
    sim = _hover_sim()
    en = sim.app.energy
    rng = np.random.default_rng(3)
    pos = []
    for i in range(60):
        lm = make_hand("open", cx=0.55, cy=0.8)
        lm[:, :2] += rng.normal(0, 0.0015, (21, 2))       # ~2 px landmark noise
        sim.step(lm)
        pos.append(en.pos.copy())
    jitter = float(np.std(np.diff(np.array(pos[20:]), axis=0)))
    p0 = en.pos.copy()
    sim.step(make_hand("open", cx=0.62, cy=0.8), 40)
    moved = en.pos[0] - p0[0]
    if jitter > 1.0 or not (70 < moved < 110):
        raise AssertionError(f"jitter {jitter:.2f} px/frame, moved {moved:.0f} px (hand moved 90 px)")
    return f"frame-to-frame jitter {jitter:.2f} px with noisy landmarks; follows a 90 px move ({moved:.0f} px)"


def t9_throw_and_reset():
    sim = _hover_sim()
    en = sim.app.energy
    sim.step(make_hand("open", cx=0.55, cy=0.8), 25)
    for i in range(30):                                   # ordinary movement (~4 palm/s)
        sim.step(make_hand("open", cx=0.55 + 0.006 * i, cy=0.8))
    if en.state != "HOVER":
        raise AssertionError(f"ordinary movement changed state to {en.state}")
    for i in range(10):                                   # fast throw to the left
        sim.step(make_hand("open", cx=0.72 - 0.035 * i, cy=0.8))
    if en.state != "LAUNCHED" or en.vel[0] >= 0:
        raise AssertionError(f"no left throw: {en.state} vel {en.vel}")
    sim.step(make_hand("open", cx=0.4, cy=0.8), 60)
    if en.state != "DORMANT":
        raise AssertionError(f"not reset: {en.state}")
    sim.step(make_hand("open", cx=0.4, cy=0.8), 45)       # palm still open: no auto re-summon
    if en.stats["summons"] != 1:
        raise AssertionError("re-summoned without re-opening the hand")
    sim.step(make_hand("fist", cx=0.4, cy=0.8), 12)
    sim.step(make_hand("open", cx=0.4, cy=0.8), 45)
    if en.stats["summons"] != 2 or en.state != "HOVER":
        raise AssertionError(f"no new summon after re-opening: {en.stats['summons']} {en.state}")
    return "ordinary movement ignored, fast throw launches left, flies off, resets, re-summons only after re-opening"


def t9_push():
    sim = _hover_sim()
    en = sim.app.energy
    sim.step(make_hand("open", cx=0.55, cy=0.8), 25)
    for i in range(8):
        sim.step(scale_hand(make_hand("open", cx=0.55, cy=0.8), 1.0 + 0.07 * i))
    if en.state != "LAUNCHED" or en.launch["kind"] != "push":
        raise AssertionError(f"push not detected: {en.state}")
    return "fast forward push (palm grows) launches the core into the screen"


def t9_charge_and_pulse():
    # low on screen so the pinch is in empty space (a pinch on a 3D object grabs it)
    sim = Sim(energy=True)
    en = sim.app.energy
    Y = 0.93
    sim.step(make_hand("open", cx=0.55, cy=Y), 70)
    sim.step(make_hand("pinch", cx=0.55, cy=Y), 48)      # 1.6 s pinch
    c1 = en.charge
    sim.step(make_hand("open", cx=0.55, cy=Y), 30)        # release, no flick
    c2 = en.charge
    sim.step(make_hand("pinch", cx=0.55, cy=Y), 20)
    sim.step(make_hand("open", cx=0.55, cy=Y), 2)
    for i in range(6):                                    # flick right after release
        sim.step(make_hand("open", cx=0.55 + 0.03 * i, cy=Y))
    if not (0.45 < c1 < 0.75) or abs(c2 - c1) > 0.06:   # <= 4 debounce frames after release
        raise AssertionError(f"charge {c1:.2f} -> {c2:.2f}")
    if en.stats["pulses"] != 1 or en.state != "HOVER" or en.charge > 0.01:
        raise AssertionError(f"pulse {en.stats['pulses']}, state {en.state}, charge {en.charge:.2f}")
    return f"pinch 1.6 s -> {c1 * 100:.0f} %, release keeps {c2 * 100:.0f} %, release + flick -> 1 pulse (core stays, no throw)"


def t9_dismiss_and_lost():
    sim = _hover_sim()
    en = sim.app.energy
    sim.step(make_hand("fist", cx=0.55, cy=0.8), 45)
    sim.step(make_hand("fist", cx=0.55, cy=0.8), 30)
    a = en.state
    sim2 = _hover_sim()
    sim2.step(None, 70)
    b = sim2.app.energy.state
    if a != "DORMANT" or b != "DORMANT":
        raise AssertionError(f"fist -> {a}, hand lost -> {b}")
    return "fist held 1 s dismisses, hand lost 1.2 s dissipates"


def t9_shield():
    sim = Sim(energy=True)
    en = sim.app.energy
    left = make_hand("open", cx=0.3, cy=0.8)
    sim.step(make_hand("open", cx=0.7, cy=0.8), 4, second=left)
    sim.step(make_hand("open", cx=0.7, cy=0.8), 15, second=left)
    on = en.shield_on
    r1 = en.shield_r
    sim.step(make_hand("open", cx=0.8, cy=0.8), 20, second=make_hand("open", cx=0.2, cy=0.8))
    r2 = en.shield_r
    sim.step(make_hand("open", cx=0.8, cy=0.8), 15, second=None)
    if not on or not r2 > r1 + 40 or en.shield_on or en.stats["summons"] != 0:
        raise AssertionError(f"on {on}, r {r1:.0f}->{r2:.0f}, off {not en.shield_on}, summons {en.stats['summons']}")
    return f"two open palms -> shield, radius {r1:.0f}->{r2:.0f} px when hands move apart, off when one hand leaves"


def t9_ui_pinch_does_not_charge():
    sim = _hover_sim()
    en = sim.app.energy
    wm = sim.app.wm
    wm.open("keyboard", sim.t - 1)
    sim.step(make_hand("open", cx=0.55, cy=0.8), 10)
    x, y = sim.widget("keyboard", "k_Q")
    sim.point(x, y, 0.2)
    sim.step(sim.pinch_at(x, y + 12), 30)
    if sim.app.text.text != "q" or en.charge > 0.01:
        raise AssertionError(f"text {sim.app.text.text!r}, charge {en.charge:.2f}")
    return "pinch on a keyboard key types it and does not charge the core"


def t9_orbit():
    import math
    sim = Sim(energy=True)
    en = sim.app.energy
    Y = 0.9
    sim.step(make_hand("open", cx=0.6, cy=Y), 70)
    p0 = en.pos.copy()
    track = []
    for i in range(40):                                   # one circle of the hand in ~1.3 s
        a = i / 40 * 2 * math.pi * 1.1
        sim.step(make_hand("open", cx=0.6 + 0.045 * math.cos(a), cy=Y - 0.04 + 0.045 * math.sin(a)))
        track.append(en.pos.copy())
    spread = float(np.ptp(np.array(track[-12:]), axis=0).max())
    if abs(en.ring_boost) < 2 or en.state != "HOVER":
        raise AssertionError(f"ring boost {en.ring_boost:.2f}, state {en.state}")
    return f"circular hand motion spins the rings (boost {en.ring_boost:.1f} rad/s); core moved {spread:.0f} px while the hand circled ~115 px"


def t9_slow_camera_stability():
    """Real cameras can run at 8-15 fps; the follow spring must stay stable."""
    from gestures import GestureEngine
    import energy
    eng = GestureEngine(W, H)
    en = energy.EnergySystem(W, H)
    t = 0.0
    rng = np.random.default_rng(4)
    for i in range(200):
        lm = make_hand("open", cx=0.5 + 0.1 * np.sin(i / 15), cy=0.8)
        gf = eng.update(lm, now=t)
        en.update(gf, None, t, gf.events)
        t += float(rng.choice([0.1, 0.12, 0.033, 0.2]))      # irregular, slow frames
        if not np.all(np.isfinite(en.pos)) or np.abs(en.pos).max() > 5000:
            raise AssertionError(f"core position blew up at step {i}: {en.pos}")
    return f"200 frames at 5-30 fps: core stays on screen ({en.pos.round(0)})"


def t91_wink_logic():
    from face import FaceInfo, WinkDetector
    wd = WinkDetector()
    eye_a, eye_b = (500.0, 250.0), (600.0, 250.0)
    f = lambda a, b: FaceInfo(a, b, eye_a, eye_b, 30.0)  # noqa: E731
    t, fired = 0.0, []
    def run(face, n):
        nonlocal t
        for _ in range(n):
            r = wd.update(face, t)
            if r is not None:
                fired.append((round(t, 2), r))
            t += 1 / 30
    run(f(0.05, 0.05), 10)                # both eyes open
    run(f(0.9, 0.9), 6)                   # normal blink (both eyes): ignored
    run(f(0.05, 0.05), 10)
    run(f(0.9, 0.1), 1)                   # one-frame glitch: ignored
    run(f(0.05, 0.05), 10)
    n_before = len(fired)
    run(f(0.85, 0.12), 12)                # real wink, 0.4 s: fires once
    run(f(0.05, 0.05), 10)
    run(f(0.1, 0.9), 12)                  # other eye within cooldown: ignored
    if n_before != 0 or len(fired) != 1 or fired[0][1] != eye_a:
        raise AssertionError(f"fired {fired}")
    t += 3.0
    run(f(0.1, 0.9), 12)                  # after cooldown: other eye fires
    if len(fired) != 2 or fired[1][1] != eye_b:
        raise AssertionError(f"fired {fired}")
    return "both-eye blink and 1-frame glitch ignored; wink fires once; cooldown respected; either eye works"


def t91_visor_render():
    from face import FaceInfo
    sim = Sim(energy=True)
    sim.app.settings["tog_visor"] = True
    sim.step(make_hand("open", cx=0.6, cy=0.85), 10)
    face = FaceInfo(0.9, 0.05, (640.0, 230.0), (720.0, 230.0), 28.0)
    for i in range(12):
        sim.app.process(sim.bg, make_hand("open", cx=0.6, cy=0.85), sim.t, face=face)
        sim.t += 1 / 30
    on = sim.app.visor.active
    n = len(sim.app.visor.targets)
    sim.step(make_hand("open", cx=0.6, cy=0.85), 90)
    if not on or n < 3 or sim.app.visor.active:
        raise AssertionError(f"active {on}, targets {n}, still active {sim.app.visor.active}")
    return f"wink in App -> visor scan with {n} real targets, finishes after 2.6 s"


def t9_render():
    import time
    sim = _hover_sim()
    sim.step(make_hand("pinch", cx=0.55, cy=0.8), 20)
    t0 = time.perf_counter()
    sim.step(make_hand("open", cx=0.6, cy=0.8), 30, second=make_hand("open", cx=0.25, cy=0.8))
    ms = (time.perf_counter() - t0) / 30 * 1000
    return f"core + shield frames render ({ms:.0f} ms/frame on this machine, not your PC)"


# ====================================================================== Stage 10 NEXUS
def t10_imports():
    import nexus_hud, pc_control, powers, voice  # noqa: F401
    return "voice, pc_control, powers, nexus_hud import"


def t10_voice_parse():
    from voice import parse_line
    cases = {
        "CMD|quantix shield|0.9": "shield",
        "CMD|computer open draw|0.8": "open:draw",
        "CMD|shield|0.9": None,                    # wake word missing
        "CMD|quantix shield|0.2": None,            # not confident
        "CMD|quantix bananas|0.9": None,           # not a command
        "READY|en-US": None,
        "CMD|Quantix Freeze Time|0,77": "freeze",   # comma decimal (some Windows locales)
    }
    for line, want in cases.items():
        r = parse_line(line)
        got = r[0] if r else None
        if got != want:
            raise AssertionError(f"{line!r}: got {got}, want {want}")
    return f"{len(cases)} lines parsed correctly (wake word + confidence enforced)"


def t10_voice_to_app():
    from voice import VoiceControl
    sim = Sim(energy=True)
    sim.app.voice = VoiceControl(enabled=False)
    sim.app.voice.inject("shield")
    sim.rest(2)
    on = sim.app.energy.shield_on
    sim.rest(int(30 * 1.5))
    still = sim.app.energy.shield_on
    sim.rest(int(30 * 2.2))
    off = not sim.app.energy.shield_on
    sim.app.voice.inject("open draw")
    sim.rest(2)
    drawn = sim.app.wm.is_open("draw")
    if not (on and still and off and drawn):
        raise AssertionError(f"shield on {on}, held {still}, off {off}, draw open {drawn}")
    heard = sim.app.voice.last_heard
    return f"'QUANTIX SHIELD' -> shield for 3 s then off; 'QUANTIX OPEN DRAW' opened Draw (heard: {heard})"


def t10_all_commands():
    from voice import PHRASES
    import main
    sim = Sim(energy=True)
    sim.app.voice = None
    cmds = sorted(set(PHRASES.values()) | set(main.NEW_KEYS.values()) - {"voice_toggle"})
    for c in cmds:
        sim.app.command(c, sim.t)
        sim.rest(3)
    sim.app.command("pc_off", sim.t)
    sim.rest(3)
    return f"{len(cmds)} commands run without errors"


def _pc_sim():
    sim = Sim(energy=True)
    sim.app.command("pc_on", sim.t)
    return sim, sim.app.pc


def t10_pc_cursor_click_drag():
    sim, pc = _pc_sim()
    be = pc.be
    sim.point(300, 200, 0.6)
    p1 = be.cursor
    sim.point(900, 450, 0.8)
    p2 = be.cursor
    if not (p2[0] > p1[0] + 500 and p2[1] > p1[1] + 200):
        raise AssertionError(f"cursor {p1} -> {p2}")
    n0 = len(be.log)
    sim.step(sim.pinch_at(900, 450), 6)                  # quick pinch = click on the spot
    held = be.cursor
    sim.point(900, 450, 0.3)
    click_ok = pc.stats["clicks"] == 1 and math.hypot(held[0] - p2[0], held[1] - p2[1]) < 30
    sim.step(sim.pinch_at(900, 450), 4)                  # pinch, then move = drag
    sim.step(sim.pinch_at(700, 300), 15)
    dragged = be.cursor
    sim.point(700, 300, 0.4)
    ev = [e[1] for e in be.log[n0:] if e[0] == "mouse"]
    if not (click_ok and ev == [2, 4, 2, 4] and dragged[0] < held[0] - 250 and not pc.down):
        raise AssertionError(f"click ok {click_ok}, mouse {ev}, drag {held}->{dragged}, down {pc.down}")
    return (f"cursor {p1} -> {p2}; pinch clicks on the spot (cursor held still); "
            f"pinch + move drags to {dragged}; button released")


def t10_pc_smooth_and_jitter():
    from pc_control import DryBackend, PCLink
    import time
    pc = PCLink(DryBackend(), threaded=True)
    pc.start(0.0)
    pc.cursor.set_target(100, 100, snap=True)
    time.sleep(0.05)
    pc.cursor.set_target(900, 500)
    time.sleep(0.25)
    moves = [e for e in pc.be.log if e[0] == "move"]
    pc.stop()
    steps = len(moves)
    end = moves[-1][1:]
    # jitter: noisy fingertip held still
    sim, pc2 = _pc_sim()
    rng = np.random.default_rng(5)
    xs = []
    for i in range(60):
        lm = make_hand("point", cx=0.535, cy=0.86)
        lm[:, :2] += rng.normal(0, 0.0015, (21, 2))
        sim.step(lm)
        xs.append(pc2.be.cursor)
    jit = float(np.std(np.diff(np.array(xs[20:], float), axis=0)))
    if not (steps >= 15 and abs(end[0] - 900) < 15 and jit < 3.0):
        raise AssertionError(f"glide steps {steps}, end {end}, jitter {jit:.2f} px")
    return f"cursor glides in {steps} small steps (125 Hz thread); held-still jitter {jit:.2f} px/frame on a 1920 px screen"


def t10_pc_gestures():
    sim, pc = _pc_sim()
    be = pc.be
    sim.point(600, 300, 0.4)
    sim.step(make_hand("midpinch", cx=0.5, cy=0.8), 10)        # right click
    rc = [e for e in be.log if e[0] == "mouse" and e[1] == 0x0008]
    sim.point(600, 300, 0.3)
    for i in range(30):                                         # V-sign held above the start
        sim.step(make_hand("vsign", cx=0.5, cy=0.8 - min(i, 8) * 0.012))
    wheel = sum(e[2] for e in be.log if e[0] == "mouse" and e[1] == 0x0800)
    sim.point(600, 300, 0.3)
    for i in range(10):                                         # thumb + pinky moving up
        sim.step(make_hand("shaka", cx=0.5, cy=0.8 - 0.012 * i))
    vol_up = pc.stats["volume"]
    sim.point(600, 300, 0.3)
    sim.step(make_hand("three", cx=0.5, cy=0.8), 4)
    for i in range(8):                                          # 3 fingers flick up
        sim.step(make_hand("three", cx=0.5, cy=0.8 - 0.03 * i))
    tv = pc.stats["task_view"]
    if not (len(rc) == 1 and wheel > 0 and vol_up >= 2 and tv == 1):
        raise AssertionError(f"right clicks {len(rc)}, wheel {wheel}, volume steps {vol_up}, task view {tv}")
    return f"thumb+middle = 1 right click; V-sign held up scrolls ({wheel} units); thumb+pinky up = volume +{vol_up}; 3-finger flick = Task View"


def t10_pc_scroll_exit_safety():
    sim, pc = _pc_sim()
    be = pc.be
    sim.step(sim.pinch_at(600, 300), 6)
    sim.step(None, 20)                                    # hand lost while pressing
    released = not pc.down
    sim.point(600, 300, 0.4)
    be.cursor = (be.cursor[0] + 300, be.cursor[1])        # someone moves the real mouse
    sim.point(620, 300, 0.2)
    paused = pc.status.startswith("PAUSED")
    sim.point(620, 300, config.PC_PAUSE_SECONDS + 0.1)
    sim.step(make_hand("fist", cx=0.5, cy=0.75), int(30 * 1.8))
    if not (released and paused and not pc.active):
        raise AssertionError(f"released {released}, paused {paused}, active {pc.active}")
    return "button released on hand loss, real mouse pauses hand control, fist 1.5 s exits"


def _fist_then_open(sim, push):
    sim.step(make_hand("fist", cx=0.55, cy=0.8), 15)
    lm = make_hand("open", cx=0.55, cy=0.8)
    for i in range(6):
        k = 1 + (0.25 * (i + 1) / 6 if push else 0)
        sim.step(scale_hand(lm, k))
    sim.step(scale_hand(lm, 1.25 if push else 1.0), 30)


def t10_blast():
    sim = Sim(energy=True)
    _fist_then_open(sim, push=True)
    a = sim.app.blast.count
    summons_after_blast = sim.app.energy.stats["summons"]
    sim2 = Sim(energy=True)
    _fist_then_open(sim2, push=False)
    b = sim2.app.blast.count
    summon_normal = sim2.app.energy.stats["summons"]
    if not (a == 1 and summons_after_blast == 0 and b == 0 and summon_normal == 1):
        raise AssertionError(f"push blast {a}, summons {summons_after_blast}; plain open blast {b}, summons {summon_normal}")
    return "fist -> punch open = 1 blast (no core); fist -> open without push = normal core summon"


def t10_hologram():
    sim = Sim(energy=True)
    sim.app.command("hologram", sim.t)
    h = sim.app.holo
    sim.step(make_hand("open", cx=0.62, cy=0.8), 10, second=make_hand("open", cx=0.38, cy=0.8))
    r1 = h.radius
    for i in range(20):
        d = 0.12 + 0.01 * i
        sim.step(make_hand("open", cx=0.5 + d, cy=0.8), second=make_hand("open", cx=0.5 - d, cy=0.8))
    r2 = h.radius
    shield = sim.app.energy.shield_on
    if not (h.controlled and r2 > r1 * 1.3 and not shield):
        raise AssertionError(f"controlled {h.controlled}, radius {r1:.0f}->{r2:.0f}, shield {shield}")
    return f"two hands scale the hologram {r1:.0f}->{r2:.0f} px; no shield while the hologram is on"


def t10_freeze():
    sim = Sim(energy=False)
    sim.bg = np.full((H, W, 3), 90, np.uint8)
    sim.rest(2)
    sim.app.command("freeze", sim.t)
    sim.bg = np.full((H, W, 3), 200, np.uint8)            # the live camera changes
    sim.rest(10)
    frozen = sim.app.freeze.active(sim.t) and sim.app.freeze.background(sim.bg, sim.t) is not sim.bg
    sim.rest(int(30 * config.FREEZE_SECONDS))
    live = sim.app.freeze.background(sim.bg, sim.t) is sim.bg
    if not (frozen and live):
        raise AssertionError(f"frozen {frozen}, live again {live}")
    return f"camera image frozen for {config.FREEZE_SECONDS:.0f} s, then live again"


def t10_render_all():
    import time
    sim = Sim(energy=True)
    sim.app.command("hologram", sim.t)
    sim.app.command("tutorial", sim.t)
    sim.app.command("freeze", sim.t)
    sim.app.command("blast", sim.t)
    sim.step(make_hand("open", cx=0.6, cy=0.8), 10)
    sim.app.command("tutorial", sim.t)
    sim.app.command("pc_on", sim.t)
    t0 = time.perf_counter()
    out = sim.step(make_hand("point", cx=0.6, cy=0.8), 20)
    ms = (time.perf_counter() - t0) / 20 * 1000
    sim.app.command("screenshot", sim.t)
    sim.rest(2)
    if out.shape != (H, W, 3) or sim.app.last_shot != "test":
        raise AssertionError("render / screenshot failed")
    return f"hologram + blast + freeze + guide + PC LINK render ({ms:.0f} ms/frame here, not your PC)"


def _two_palms(sim, k=1.0, n=1):
    a, b = make_hand("open", cx=0.66, cy=0.8), make_hand("open", cx=0.34, cy=0.8)
    sim.step(scale_hand(a, k), n, second=scale_hand(b, k))


def t101_dragon_fire():
    sim = Sim(energy=True)
    f = sim.app.fire
    _two_palms(sim, 1.0, 20)                              # hold both palms: shield, no fire
    shield = sim.app.energy.shield_on
    no_fire = not f.firing
    for i in range(7):                                    # push towards the camera
        _two_palms(sim, 1 + 0.3 * (i + 1) / 7)
    started = f.firing and f.count == 1 and not sim.app.energy.shield_on
    t0 = sim.t
    while f.firing and sim.t - t0 < 6:                    # keep the palms open the whole time
        _two_palms(sim, 1.3)
    dur = sim.t - t0
    _two_palms(sim, 1.3, 30)                              # still open: no second burst
    once = f.count == 1
    sim.step(make_hand("fist", cx=0.66, cy=0.8), 20)      # close hands, then push again
    _two_palms(sim, 1.0, 12)
    for i in range(7):
        _two_palms(sim, 1 + 0.3 * (i + 1) / 7)
    again = f.count == 2
    if not (shield and no_fire and started and 2.8 <= dur <= 3.2 and once and again
            and sim.app.energy.stats["summons"] == 0):
        raise AssertionError(f"shield {shield}, no fire before {no_fire}, started {started}, "
                             f"lasted {dur:.2f}s, once {once}, again {again}, summons {sim.app.energy.stats['summons']}")
    return f"push = one burst of {dur:.1f} s even with palms held open; next burst only after closing the hands"


# ====================================================================== Stage 11 LAB
def t11_physics():
    sim = Sim(energy=False)
    ph = sim.app.phys
    sim.app.command("gravity", sim.t)
    y0 = {o.id: o.y for o in sim.app.scene.objects}
    sim.rest(60)                                            # 2 s: everything falls and settles
    x0, yb0, x1, yb1 = sim.app.scene.bounds
    fell = all(o.y > y0[o.id] + 50 for o in sim.app.scene.objects)
    on_floor = all(abs(o.y - (yb1 - ph.radius(o))) < 4 for o in sim.app.scene.objects)
    bounces = ph.stats["bounces"]
    # throw: grab the sphere, move fast to the left, let go
    o = [q for q in sim.app.scene.objects if q.kind == "sphere"][0]
    sim.step(sim.pinch_at(o.x, o.y), 6)
    px, py = o.x, o.y
    for i in range(6):                                      # swing to the left ...
        px, py = px - 35, py - 20
        sim.step(sim.pinch_at(px, py))
    for i in range(6):                                      # ... and open the hand while still moving
        px -= 35
        sim.step(make_hand("open", cx=px / W, cy=py / H + 0.2))
    vx = ph.bodies[o.id].vx
    sim.rest(20)
    no_overlap = True
    objs = [q for q in sim.app.scene.objects if q.dying is None]
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            d = math.hypot(objs[i].x - objs[j].x, objs[i].y - objs[j].y)
            if d < (ph.radius(objs[i]) + ph.radius(objs[j])) * 0.8:
                no_overlap = False
    sim.app.command("blast", sim.t)
    sim.rest(2)
    moved = max(math.hypot(ph.bodies[q.id].vx, ph.bodies[q.id].vy) for q in objs)
    if not (fell and on_floor and bounces > 0 and vx < -300 and no_overlap and moved > 300):
        raise AssertionError(f"fell {fell}, floor {on_floor}, bounces {bounces}, throw vx {vx:.0f}, "
                             f"no overlap {no_overlap}, blast speed {moved:.0f}")
    return (f"objects fall and rest on the floor ({bounces} hard bounces), thrown at {abs(vx):.0f} px/s, "
            f"no overlaps, blast pushes them ({moved:.0f} px/s)")


def t11_zero_g_and_modes():
    sim = Sim(energy=False)
    sim.app.command("zerog", sim.t)
    sim.rest(30)
    x0, y0, x1, y1 = sim.app.scene.bounds
    inside = all(x0 <= o.x <= x1 and y0 <= o.y <= y1 for o in sim.app.scene.objects)
    sim.app.command("physics_off", sim.t)
    p = [(o.x, o.y) for o in sim.app.scene.objects]
    sim.rest(20)
    still = all(math.hypot(o.x - a, o.y - b) < 2 for o, (a, b) in zip(sim.app.scene.objects, p))
    if not (inside and still):
        raise AssertionError(f"inside {inside}, stays put after OFF {still}")
    return "zero-g keeps objects floating inside the workspace; OFF leaves them where they are"


def t11_particles_env():
    import time
    out = {}
    sim = Sim(energy=False)
    for mode in ("swarm", "galaxy", "smoke"):
        sim.app.command(mode, sim.t)
        for i in range(10):
            sim.step(make_hand("point", cx=0.4 + 0.02 * i, cy=0.8))
        t0 = time.perf_counter()
        for i in range(10):
            sim.step(make_hand("pinch", cx=0.6 - 0.01 * i, cy=0.8))
        out[mode] = (time.perf_counter() - t0) / 10 * 1000
    lab = sim.app.lab
    tip = sim.app.gf.pts[8]
    d = np.median(np.linalg.norm(lab.sp - tip[:2].astype(np.float32), axis=1)) if lab.mode == "SWARM" else None
    smoke = float(lab.dens.sum())
    sim.app.command("particles_off", sim.t)
    sim.app.command("env", sim.t)                       # env is on by default -> off
    sim.app.command("env", sim.t)                       # and back on (glitch)
    t0 = time.perf_counter()
    sim.rest(10)
    env_ms = (time.perf_counter() - t0) / 10 * 1000
    if not (smoke > 1.0 and sim.app.env.on):
        raise AssertionError(f"smoke density {smoke:.1f}, env on {sim.app.env.on} {d}")
    return ("swarm / galaxy / smoke react to the hand; ms/frame here: " +
            ", ".join(f"{k} {v:.0f}" for k, v in out.items()) + f", environment {env_ms:.0f}")


# ====================================================================== Stage 12 ART
def t12_art_theme():
    import time
    import main
    saved = {k: getattr(config, k) for k in ART_DEFAULTS}
    for k, v in ART_DEFAULTS.items():
        setattr(config, k, v)
    try:
        app = main.App(test_mode=False, frame_size=(W, H), boot=True, camera_info="test", mode="art",
                       sound=main.SoundFX(enabled=False))
        bg = np.full((H, W, 3), 80, np.uint8)
        t = 0.0
        for i in range(int(30 * (config.BOOT_SECONDS + 0.3))):     # boot plays and finishes
            app.process(bg, None, t)
            t += 1 / 30
        booted = not app.boot.active(t)
        st = app.settings
        calm = (st["tog_clean"] and not st["tog_hints"] and not st["tog_tag"] and not st["tog_particles"]
                and not app.env.on and not app.wm.focused and len(app.scene.objects) == 0)
        t0 = time.perf_counter()
        for i in range(20):
            out = app.process(bg, make_hand("point", cx=0.5, cy=0.8), t)
            t += 1 / 30
        ms = (time.perf_counter() - t0) / 20 * 1000
        app.command("reset", t)                                       # R brings the objects back
        objs = len(app.scene.objects)
    finally:
        for k, v in saved.items():
            setattr(config, k, v)
    if not (booted and calm and objs == 4 and out.shape == (H, W, 3)):
        raise AssertionError(f"booted {booted}, calm start {calm}, objects after R {objs}")
    return f"theme {config.THEME}: calm start (no windows, objects, hints, particles), boot fades, {ms:.0f} ms/frame here"


# ====================================================================== Stage 13 VOICE PC
def t13_voice_pc():
    from pc_control import DryBackend, PCLink, SHORTCUTS
    from voice import PHRASES, VoiceControl, parse_line
    pc = PCLink(DryBackend(), threaded=False)
    bad = []
    for phrase, cmd in PHRASES.items():
        if cmd.startswith(("key:", "app:", "mouse:")) and pc.execute(cmd) in (None, "APP NOT FOUND"):
            bad.append(phrase)
    keys = [e for e in pc.be.log if e[0] == "key"]
    v = VoiceControl(enabled=False)
    v.inject("scroll down", wake=False)                       # no wake word -> ignored
    a = v.poll(0.0)
    v.inject("listen")                                        # QUANTIX LISTEN
    v.inject("scroll down", wake=False)                       # now accepted
    b = v.poll(1.0)
    c_ = None
    v.inject("go back", wake=False)
    c_ = v.poll(1.0 + config.VOICE_AWAKE_SECONDS + 61)        # long after: needs the wake word again
    x0 = pc.be.cursor
    pc.execute("mouse:mouse_right")
    moved = pc.be.cursor[0] - x0[0]
    if bad or a or [c for c, _ in b] != ["voice:listen", "pc_scroll_down"] or c_ or moved != config.VOICE_MOUSE_STEP:
        raise AssertionError(f"unmapped {bad}, no-wake {a}, listen {b}, after timeout {c_}, mouse {moved}")
    n = sum(1 for c in PHRASES.values() if c.startswith(("key:", "app:", "mouse:")))
    return (f"{len(PHRASES)} phrases; {n} PC actions all execute ({len(keys)} key events, {len(SHORTCUTS)} shortcuts); "
            f"LISTEN mode accepts commands without the wake word, then times out")



def t131_push_to_talk():
    from voice import VoiceControl, parse_line
    natural = {"please open chrome": "app:chrome", "scroll down a bit": "pc_scroll_down",
               "can you go back": "key:go_back", "launch spotify please": "app:spotify",
               "louder": "vol_up", "next song": "media_next", "type": "key:dictate"}
    bad = {k: parse_line(f"CMD|{k}|0.8", require_wake=False) for k in natural}
    bad = {k: v for k, v in bad.items() if not v or v[0] != natural[k]}
    v = VoiceControl(enabled=False)
    v.ptt_only = True
    v.inject("open chrome")                                   # even with the wake word: key not held
    a = v.poll(10.0)
    v.ptt_last = 10.0                                         # Right Ctrl held at t=10
    v.inject("please scroll down a bit", wake=False)
    b = v.poll(11.0)
    v.inject("go back", wake=False)                           # long after letting go
    c = v.poll(20.0)
    v.ptt_last = 30.0
    v.inject("blah blah", wake=False, conf=0.9)
    v.poll(30.5)
    if bad or a or [x for x, _ in b] != ["pc_scroll_down"] or c or not v.rejected:
        raise AssertionError(f"natural {bad}, no key {a}, key {b}, after {c}, rejected {v.rejected}")
    return ("natural phrasing understood (please / can you / a bit / synonyms); with push-to-talk "
            "nothing fires unless Right Ctrl was held; unclear speech is reported, not acted on")


if __name__ == "__main__":
    for name, fn in [
        ("Module imports", t_imports),
        ("Model path", t_model_path),
        ("Model loads in MediaPipe", t_model_load),
        ("Pose recognition (synthetic)", t_poses),
        ("Debounce", t_debounce),
        ("Idle hand never moves objects", t_idle_no_motion),
        ("Dwell select", t_dwell_select),
        ("Grab / move / release", t_grab_cycle),
        ("Pinch in empty space", t_pinch_empty_space),
        ("Rotate vs zoom separation", t_rotate_zoom),
        ("Swipe", t_swipe),
        ("Hand lost handling", t_hand_lost),
        ("One Euro smoothing", t_one_euro),
        ("Offline render", t_render),
        ("S8 module imports", t8_imports),
        ("S8 virtual keyboard typing", t8_keyboard),
        ("S8 calculator", t8_calculator),
        ("S8 windows: open/close/drag/swipe", t8_windows),
        ("S8 drawing canvas", t8_draw),
        ("S8 system settings", t8_system),
        ("S8 objects via window + gestures", t8_objects),
        ("S8 rendering (boot, windows, modes)", t8_render),
        ("S9 open-palm detection", t9_five_open),
        ("S9 summon once per open palm", t9_summon_once),
        ("S9 no summon: thumb folded / moving hand", t9_no_summon_when_moving_or_thumb_in),
        ("S9 core follows smoothly", t9_follow_smooth),
        ("S9 throw, cooldown, reset, re-arm", t9_throw_and_reset),
        ("S9 forward push", t9_push),
        ("S9 charge + pulse", t9_charge_and_pulse),
        ("S9 dismiss / hand lost", t9_dismiss_and_lost),
        ("S9 two-hand shield", t9_shield),
        ("S9 UI pinch is not a charge", t9_ui_pinch_does_not_charge),
        ("S9 core orbit (circle the hand)", t9_orbit),
        ("S9 slow-camera stability", t9_slow_camera_stability),
        ("S9.1 wink detection logic", t91_wink_logic),
        ("S9.1 wink -> visor scan", t91_visor_render),
        ("S9 rendering", t9_render),
        ("S10 module imports", t10_imports),
        ("S10 voice phrase parsing", t10_voice_parse),
        ("S10 voice -> actions", t10_voice_to_app),
        ("S10 every voice/key command runs", t10_all_commands),
        ("S10 PC LINK cursor + click + drag", t10_pc_cursor_click_drag),
        ("S10 PC LINK safety / exit", t10_pc_scroll_exit_safety),
        ("S10.2 PC LINK smooth cursor", t10_pc_smooth_and_jitter),
        ("S10.2 PC LINK right click / scroll / volume / task view", t10_pc_gestures),
        ("S10 repulsor blast", t10_blast),
        ("S10 two-hand hologram", t10_hologram),
        ("S10 time freeze", t10_freeze),
        ("S10 rendering (all new effects)", t10_render_all),
        ("S10.1 dragon fire: one 3 s burst", t101_dragon_fire),
        ("S11 physics: gravity, floor, throw, collisions, blast", t11_physics),
        ("S11 zero-g + physics off", t11_zero_g_and_modes),
        ("S11 particle lab + sci-fi environment", t11_particles_env),
        ("S12 art theme: calm start", t12_art_theme),
        ("S13 voice controls the PC", t13_voice_pc),
        ("S13.1 push-to-talk + natural phrasing", t131_push_to_talk),
    ]:
        check(name, fn)

    print("\nQUANTIX SELF TEST (Stage 7 + 8 + 9 + 10)")
    print("-" * 60)
    for ok, name, detail in RESULTS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    failed = sum(1 for r in RESULTS if not r[0])
    print("-" * 60)
    print(f"{len(RESULTS) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
