"""
QUANTIX ULTIMATE - Stage 7
self_test.py - checks that run WITHOUT a webcam.

    python self_test.py

Checks: module imports, model path, MediaPipe model loading, and the gesture
state machine using synthetic (computer-generated) hand poses.
Synthetic hands are only a logic test; real-hand behaviour must be checked
with your webcam.
"""

import sys
import traceback

import numpy as np

import config

W, H = 1280, 720
RESULTS = []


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

    def __init__(self):
        import main
        self.main = main
        self.app = main.App(test_mode=True, frame_size=(W, H), boot=False, camera_info="test")
        self.t = 0.0
        self.bg = np.full((H, W, 3), 70, np.uint8)

    def step(self, lm, n=1):
        out = None
        for _ in range(n):
            out = self.app.process(self.bg, lm, self.t)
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
    ]:
        check(name, fn)

    print("\nQUANTIX SELF TEST (Stage 7 + Stage 8)")
    print("-" * 60)
    for ok, name, detail in RESULTS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    failed = sum(1 for r in RESULTS if not r[0])
    print("-" * 60)
    print(f"{len(RESULTS) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
