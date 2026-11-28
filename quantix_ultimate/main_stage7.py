"""
QUANTIX ULTIMATE - Stage 7
main.py - one integrated app: camera -> MediaPipe -> gestures -> scene + UI -> screen.

Run from PowerShell (see README.md):
    ..\\.venv\\Scripts\\python.exe main.py

Keys:  Q / Esc quit   C clean feed   H hints   1 2 3 panels   R reset all   F fullscreen
"""

import argparse
import sys
import time

import cv2
import numpy as np

import config
import fx as fx_mod
import gestures
import scene as scene_mod
import ui as ui_mod
from camera import Camera, FPSCounter

ACTION_TOAST = {
    "reset_sel": "POSITION RESET",
    "delete_sel": "OBJECT DELETED",
    "reset_all": "SCENE RESET",
}


class App:
    def __init__(self, test_mode=False, frame_size=None, clean=None):
        self.test_mode = test_mode
        self.size = None
        self.toggles = {
            "tog_clean": config.START_CLEAN_FEED if clean is None else clean,
            "tog_hints": config.START_HINTS,
            "tog_particles": config.START_PARTICLES,
            "tog_trails": config.START_TRAILS,
            "tog_skeleton": config.START_SKELETON,
            "tog_bloom": config.START_BLOOM,
        }
        self.loop_fps = FPSCounter()
        self.camera_fps = 0.0
        self.inference_ms = None
        self.last_now = None
        if frame_size:
            self._build(*frame_size, now=0.0)

    # ------------------------------------------------------------------ setup
    def _build(self, w, h, now):
        self.size = (w, h)
        self.ui = ui_mod.UI(w, h)
        self.scene = scene_mod.Scene(w, h, self.ui.play_bounds, now)
        self.engine = gestures.GestureEngine(w, h)
        self.fx = fx_mod.FX(w, h)

    def hit_test(self, x, y):
        return self.ui.hit_test(x, y) or self.scene.hit_test(x, y)

    # ------------------------------------------------------------------ actions
    def run_action(self, bid, now, where):
        sc, ui = self.scene, self.ui
        label = None
        if bid.startswith("tab_"):
            ui.set_panel(int(bid[4:]), now)
            label = ui_mod.PANELS[ui.panel]
        elif bid.startswith("sel_"):
            obj, spawned = sc.select_kind(bid[4:], now)
            if obj is not None:
                label = f"{scene_mod.LABELS[obj.kind]} {'SPAWNED' if spawned else 'SELECTED'}"
                self.fx.burst(obj.x, obj.y)
            else:
                label = f"LIMIT: {config.MAX_OBJECTS} OBJECTS"
        elif bid.startswith("spawn_"):
            obj = sc.spawn(bid[6:], now)
            if obj is not None:
                label = f"{scene_mod.LABELS[obj.kind]} SPAWNED"
                self.fx.burst(obj.x, obj.y, n=40)
            else:
                label = f"LIMIT: {config.MAX_OBJECTS} OBJECTS"
        elif bid == "reset_sel":
            if sc.selected and sc.reset(sc.selected.id):
                label = ACTION_TOAST[bid]
        elif bid == "delete_sel":
            o = sc.selected
            if o is not None:
                self.fx.burst(o.x, o.y, color=config.VIOLET, n=45)
                sc.delete(o.id, now)
                label = f"{scene_mod.LABELS[o.kind]} DELETED"
            else:
                label = "NOTHING SELECTED"
        elif bid == "reset_all":
            sc.reset_all(now)
            label = ACTION_TOAST[bid]
        elif bid in self.toggles:
            self.toggles[bid] = not self.toggles[bid]
            name = next(b.label for b in ui.buttons[2] if b.id == bid)
            label = f"{name} {'ON' if self.toggles[bid] else 'OFF'}"
            if bid == "tog_trails":
                self.fx.trail.clear()
        if label:
            ui.toast(label, now)
        if where is not None:
            self.fx.burst(where[0], where[1], n=18)

    def handle_events(self, gf, now):
        sc = self.scene
        for name, data in gf.events:
            if name == "select":
                kind, tid = data["target"]
                if kind == "ui":
                    self.run_action(tid, now, gf.cursor)
                elif kind == "obj" and sc.select(tid):
                    o = sc.get(tid)
                    self.ui.toast(f"{scene_mod.LABELS[o.kind]} SELECTED", now)
                    self.fx.burst(o.x, o.y)
            elif name == "grab_start":
                if sc.begin_grab(data["target"][1], data["point"]):
                    self.fx.burst(*data["point"], color=config.VIOLET, n=16)
            elif name == "grab_move":
                sc.grab_move(data["point"])
            elif name == "grab_end":
                sc.end_grab()
            elif name == "rotate":
                sc.rotate(data["dx"], data["dy"], now)
            elif name == "zoom":
                sc.zoom(data["amount"])
            elif name == "swipe":
                self.ui.switch(-data["direction"], now)
                self.ui.toast(ui_mod.PANELS[self.ui.panel], now, config.VIOLET)

    # ------------------------------------------------------------------ frame
    def process(self, frame, landmarks, now):
        """frame: mirrored BGR camera image. landmarks: (21,3) normalised or None."""
        h, w = frame.shape[:2]
        if self.size != (w, h):
            self._build(w, h, now)
        dt = 1 / 30 if self.last_now is None else min(max(now - self.last_now, 1e-3), 0.1)
        self.last_now = now
        self.loop_fps.tick(now)

        gf = self.engine.update(landmarks, now=now, hit_test=self.hit_test)
        self.handle_events(gf, now)
        self.scene.update(dt, now)
        self.fx.update(dt)
        return self.render(frame, gf, now)

    def render(self, frame, gf, now):
        t, s = self.toggles, self.ui.s
        fx = self.fx
        # fixed draw order: background, particles, objects, trails, hand, UI, cursor, text
        canvas = fx.background.apply(frame)
        glow = fx.new_glow()
        if t["tog_particles"]:
            fx.particles.draw(canvas, glow, now)
        self.scene.draw(canvas, glow, now, self.ui.text)
        fx.bursts.draw(canvas, glow, s)
        if t["tog_trails"]:
            fx.trail.add(gf.cursor if gf.state in ("HOVER", "SELECT") else None, now)
            fx.trail.draw(canvas, glow, now, s)
        if t["tog_skeleton"] and gf.pts is not None:
            fx_mod.draw_hand(canvas, glow, gf.pts, gf.state, s)

        state = {k: v for k, v in t.items()}
        counts = {}
        for o in self.scene.objects:
            if o.dying is None:
                counts[o.kind] = counts.get(o.kind, 0) + 1
        state["counts"] = counts
        sel = self.scene.selected
        state["selected_kind"] = sel.kind if sel else None
        state["sel_label"] = scene_mod.LABELS[sel.kind] if sel else None
        state["sel_scale"] = f"{sel.tscale:.2f}x" if sel else None
        state["n_objects"] = f"{sum(counts.values())} / {config.MAX_OBJECTS}"
        self.ui.draw_panel(canvas, glow, gf, state, now)
        self.ui.draw_cursor(canvas, glow, gf, now)
        if t["tog_bloom"]:
            canvas = fx_mod.apply_bloom(canvas, glow)

        # crisp text and bars after the bloom
        fps = self.loop_fps.fps
        info = {
            "fps_text": (f"{fps:.0f}" + (f" / CAM {self.camera_fps:.0f}" if self.camera_fps else ""))
            if fps > 0 else "--",
            "tracking": gf.tracking,
            "gesture": f"{gf.pose} - {gf.state}" if gf.hand_present else "NO HAND",
        }
        self.ui.draw_top_bar(canvas, glow, info, t["tog_clean"])
        if t["tog_hints"]:
            self.ui.draw_hints(canvas)
        self.ui.draw_toasts(canvas, glow, now)
        if not t["tog_clean"] and self.inference_ms is not None:
            self.ui.text(canvas, f"MEDIAPIPE {self.inference_ms:.0f} ms",
                         (self.size[0] - int(24 * s), self.ui.top_h + int(10 * s)), 10,
                         config.GREY, "rt")
        return canvas


# ---------------------------------------------------------------------- live run
def parse_args(argv=None):
    p = argparse.ArgumentParser(description="QUANTIX ULTIMATE - Stage 7")
    p.add_argument("--camera", type=int, default=config.CAMERA_INDEX, help="webcam index (0, 1, ...)")
    p.add_argument("--width", type=int, default=config.CAMERA_WIDTH)
    p.add_argument("--height", type=int, default=config.CAMERA_HEIGHT)
    p.add_argument("--fps", type=int, default=config.CAMERA_FPS)
    p.add_argument("--clean", action="store_true", help="start in clean-feed mode")
    p.add_argument("--no-mirror", action="store_true", help="do not mirror the camera")
    p.add_argument("--fullscreen", action="store_true")
    p.add_argument("--video", default=None, help="use a video file instead of the webcam (testing)")
    return p.parse_args(argv)


def run(argv=None):
    args = parse_args(argv)
    from tracker import HandTracker   # imported here so self_test can import main without MediaPipe start-up

    print("QUANTIX ULTIMATE - STAGE 7")
    print(f"Model: {config.MODEL_PATH}")
    try:
        tracker = HandTracker()
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}")
        return 1

    cam = Camera(args.video if args.video else args.camera, args.width, args.height, args.fps)
    if not cam.start():
        print(f"ERROR: {cam.error}")
        tracker.close()
        return 1
    print(f"Camera {args.camera} opened via {cam.backend}: "
          f"{cam.width}x{cam.height} (requested {args.width}x{args.height})")
    print("Keys: Q quit | C clean feed | H hints | 1/2/3 panels | R reset | F fullscreen")

    app = App(clean=args.clean)
    mirror = config.MIRROR and not args.no_mirror
    cv2.namedWindow(config.WINDOW_NAME, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(config.WINDOW_NAME, cam.width, cam.height)
    fullscreen = args.fullscreen
    if fullscreen:
        cv2.setWindowProperty(config.WINDOW_NAME, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    start = time.perf_counter()
    last_id = -1
    try:
        while True:
            if not cam.running:
                print(f"ERROR: {cam.error}")
                break
            fid, frame = cam.read()
            if frame is None or fid == last_id:
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                continue
            last_id = fid
            if mirror:
                frame = cv2.flip(frame, 1)
            now = time.perf_counter()
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            hands = tracker.detect(rgb, (now - start) * 1000.0)
            app.inference_ms = tracker.last_inference_ms
            app.camera_fps = cam.fps
            landmarks = hands[0].landmarks if hands else None

            out = app.process(frame, landmarks, now)
            cv2.imshow(config.WINDOW_NAME, out)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            if key == ord("c"):
                app.toggles["tog_clean"] = not app.toggles["tog_clean"]
            elif key == ord("h"):
                app.toggles["tog_hints"] = not app.toggles["tog_hints"]
            elif key in (ord("1"), ord("2"), ord("3")):
                app.ui.set_panel(key - ord("1"), now)
            elif key == ord("r"):
                app.scene.reset_all(now)
                app.ui.toast("SCENE RESET", now)
            elif key == ord("f"):
                fullscreen = not fullscreen
                cv2.setWindowProperty(config.WINDOW_NAME, cv2.WND_PROP_FULLSCREEN,
                                      cv2.WINDOW_FULLSCREEN if fullscreen else cv2.WINDOW_NORMAL)
            # closing the window with the X button
            if cv2.getWindowProperty(config.WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cam.stop()
        tracker.close()
        cv2.destroyAllWindows()
        print("QUANTIX SHUTDOWN")
    return 0


if __name__ == "__main__":
    sys.exit(run())
