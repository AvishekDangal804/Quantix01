"""
QUANTIX 3D PROTOTYPE - proto_selftest.py
Checks that run WITHOUT a webcam: the shaders compile, the HDR post chain builds,
the existing QUANTIX energy logic drives the 3D core (summon -> follow -> charge ->
throw), the core lands on the palm, and frames are saved to test_frames\\.

    ..\\.venv\\Scripts\\python.exe proto_selftest.py           (opens a small window)
    ..\\.venv\\Scripts\\python.exe proto_selftest.py --headless (no window, CI / sandbox)
"""

import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import proto_main as P  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))


def backdrop(w=1280, h=720):
    """A stand-in camera image: a dim room and a person-shaped silhouette."""
    import cv2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.zeros((h, w, 3), np.float32)
    img[..., 0] = 45 + 35 * (yy / h)
    img[..., 1] = 50 + 25 * (xx / w)
    img[..., 2] = 60 + 20 * (1 - yy / h)
    cv2.ellipse(img, (640, 600), (260, 330), 0, 0, 360, (70, 85, 110), -1)
    cv2.circle(img, (640, 300), 115, (95, 115, 150), -1)
    img = cv2.GaussianBlur(img, (0, 0), 7) + np.random.default_rng(1).normal(0, 3, (h, w, 3))
    return np.clip(img, 0, 255).astype(np.uint8)


def main():
    headless = "--headless" in sys.argv
    args = P.parse_args(["--headless", "--fps", "0"] if headless else
                        ["--width", "1280", "--height", "720", "--no-camera", "--fps", "0"])
    args.demo = False
    t0 = time.perf_counter()
    app = P.build_app(args)
    check("Window + HDR post chain + shaders build", app.final is not None,
          f"{(time.perf_counter() - t0):.1f} s")
    gsg = app.win.getGsg()
    check("OpenGL driver", True, f"{gsg.getDriverRenderer()} / GLSL {gsg.getDriverShaderVersionMajor()}."
          f"{gsg.getDriverShaderVersionMinor()}")
    app.upload_frame(backdrop())
    out = HERE / "test_frames"
    out.mkdir(exist_ok=True)
    clock = [0.0]

    def run(lm_fn, seconds, fps=30, shot=None):
        n = int(seconds * fps)
        for i in range(n):
            clock[0] += 1 / fps
            app.sim_now = clock[0]
            app.step(lm_fn(i, n), None, clock[0], 1 / fps)
            app.graphicsEngine.renderFrame()
        if shot:
            app.graphicsEngine.renderFrame()
            from panda3d.core import Filename, PNMImage
            img = PNMImage()
            app.win.getScreenshot(img)
            img.write(Filename.fromOsSpecific(str(out / shot)))

    run(lambda i, n: None, 0.5, shot="0_empty.png")
    hand = lambda i, n: P.make_hand("open", 0.58, 0.82)        # noqa: E731
    run(hand, 0.6, shot="1_summoning.png")
    run(hand, 1.0, shot="2_hover.png")
    en = app.energy
    check("Open palm summons the core (existing energy.py)", en.state == "HOVER" and en.stats["summons"] == 1,
          f"state {en.state}")
    # sphere on the palm: project the 3D core centre back to the frame and compare with the logic position
    from panda3d.core import Point2, Point3
    p3 = app.cam.getRelativePoint(app.render, app.core.getPos(app.render))
    p2 = Point2()
    app.camLens.project(Point3(p3), p2)
    sx = (p2.x + 1) / 2 * app.frame_w
    sy = (1 - p2.y) / 2 * app.frame_h
    err = math.hypot(sx - en.pos[0], sy - en.pos[1])
    check("3D core projects onto the hand position", err < 3.0, f"{err:.2f} px off")
    # follow: move the hand, the core follows
    x0 = app.core.getX()
    run(lambda i, n: P.make_hand("open", 0.58 + 0.15 * i / n, 0.82), 1.0)
    run(lambda i, n: P.make_hand("open", 0.73, 0.82), 0.5, shot="3_moved.png")
    check("Core follows the hand in 3D", app.core.getX() > x0 + 0.5, f"x {x0:.2f} -> {app.core.getX():.2f}")
    # charge with a pinch
    run(lambda i, n: P.make_hand("pinch", 0.73, 0.82), 2.0, shot="4_charged.png")
    check("Pinch charges the core", en.charge > 0.5, f"charge {en.charge * 100:.0f}%")
    # throw: open + fast move left
    run(lambda i, n: P.make_hand("open", 0.73, 0.82), 0.5)
    run(lambda i, n: P.make_hand("open", 0.73 - 0.5 * i / n, 0.82), 0.25)
    run(lambda i, n: None, 0.15, shot="5_thrown.png")
    check("Fast move throws the core", en.stats["throws"] >= 1, f"state {en.state}, throws {en.stats['throws']}")
    # finger snap -> message
    run(lambda i, n: None, 0.5)
    run(lambda i, n: P.make_hand("snap_ready", 0.5, 0.8), 0.2)
    run(lambda i, n: P.make_hand("snap_done", 0.5, 0.8), 0.07)
    run(lambda i, n: P.make_hand("snap_done", 0.5, 0.8), 0.3, shot="6_snap_message.png")
    shown = not app.msg_root.isHidden()
    check("Finger snap shows 'YOU ARE SEEING AVI'", app.snap.count == 1 and shown,
          f"snaps {app.snap.count}, message {'visible' if shown else 'hidden'}")
    run(lambda i, n: P.make_hand("pinch", 0.5, 0.8), 0.6)
    run(lambda i, n: P.make_hand("open", 0.5, 0.8), 0.6)
    check("A normal pinch is not a snap", app.snap.count == 1, f"snaps {app.snap.count}")
    # rendering speed in this environment
    t1 = time.perf_counter()
    for i in range(20):
        app.graphicsEngine.renderFrame()
    ms = (time.perf_counter() - t1) / 20 * 1000
    check("Frames render", True, f"{ms:.1f} ms per frame HERE ({gsg.getDriverRenderer()}) - not your RTX 4060")

    print("\nQUANTIX 3D PROTOTYPE SELF TEST")
    print("-" * 60)
    for ok, name, detail in RESULTS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    failed = sum(1 for r in RESULTS if not r[0])
    print("-" * 60)
    print(f"{len(RESULTS) - failed} passed, {failed} failed   (frames saved in {out})")
    app.destroy()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
