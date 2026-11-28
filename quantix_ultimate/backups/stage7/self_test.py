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
    ]:
        check(name, fn)

    print("\nQUANTIX STAGE 7 SELF TEST")
    print("-" * 60)
    for ok, name, detail in RESULTS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    failed = sum(1 for r in RESULTS if not r[0])
    print("-" * 60)
    print(f"{len(RESULTS) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
