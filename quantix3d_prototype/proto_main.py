"""
QUANTIX 3D PROTOTYPE - proto_main.py
A separate, experimental real-time 3D renderer for QUANTIX built on Panda3D.

It re-uses the EXISTING QUANTIX code (read-only, imported from ..\\quantix_ultimate):
camera.py, pipeline.py, tracker.py (MediaPipe), gestures.py and energy.py.
Only the drawing is new: GPU shaders for a plasma energy core, a glass shell,
metal / chrome / glass rings lit by the core, GPU particles, shock rings and an
HDR bloom + post-processing chain.

Run:  ..\\.venv\\Scripts\\python.exe proto_main.py            (webcam)
      ..\\.venv\\Scripts\\python.exe proto_main.py --demo     (no webcam: a simulated hand)
Snap your fingers (thumb + middle finger) -> "YOU ARE SEEING AVI" appears.
Keys: Esc/Q quit   N show the snap message   H hide/show stats   L hand dots   B bloom on/off   D demo hand
      1 / 2 quality High / Medium   F fullscreen   S screenshot (captures\\)

Every second a line is added to metrics_v2.csv: render FPS, frame time, tracking FPS,
MediaPipe time, and GPU load + memory from nvidia-smi (when available).
"""

import argparse
import csv
import math
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QU = HERE.parent / "quantix_ultimate"
sys.path.insert(0, str(QU))

import numpy as np                                                        # noqa: E402

import config                                                             # noqa: E402  (QUANTIX, read-only)
from energy import EnergySystem                                           # noqa: E402
from gestures import GestureEngine                                        # noqa: E402

import geometry                                                           # noqa: E402
from snap import SnapDetector                                             # noqa: E402
import shaders as S                                                       # noqa: E402

QUALITY = {"HIGH": {"particles": 5000, "bloom": 0.7}, "MEDIUM": {"particles": 2500, "bloom": 0.6}}
DEPTH = 10.0                        # the core floats this far in front of the camera (world units)


def make_hand(pose="open", cx=0.5, cy=0.72, k=1.0):
    """Synthetic MediaPipe-style landmarks (same construction as QUANTIX self_test)."""
    seg = 0.045
    p = np.zeros((21, 3))
    p[0] = [cx, cy, 0]
    mcp_x = {"index": -0.035, "middle": -0.012, "ring": 0.012, "pinky": 0.035}
    base = {"index": 5, "middle": 9, "ring": 13, "pinky": 17}
    ext = {"open": {"index", "middle", "ring", "pinky"}, "fist": set(),
           "pinch": {"middle", "ring", "pinky"}, "snap_ready": {"index", "ring", "pinky"},
           "snap_done": {"index"}}[pose]
    for f, b in base.items():
        mcp = np.array([cx + mcp_x[f], cy - 0.16, 0.0])
        p[b] = mcp
        if f in ext:
            for j in (1, 2, 3):
                p[b + j] = mcp + [0, -j * seg, 0]
        else:
            p[b + 1] = mcp + [0, -seg, -0.02]
            p[b + 2] = mcp + [0, -seg, -0.06]
            p[b + 3] = mcp + [0, -0.005, -0.06]
    p[1] = [cx - 0.05, cy - 0.03, 0]
    p[2] = [cx - 0.08, cy - 0.07, 0]
    p[3] = [cx - 0.095, cy - 0.11, 0]
    p[4] = [cx - 0.105, cy - 0.15, 0]
    if pose == "pinch":
        m = p[5]
        p[6] = m + [0, -seg, -0.01]
        p[7] = m + [-0.01, -1.6 * seg, -0.035]
        p[8] = m + [-0.025, -1.8 * seg, -0.06]
        p[3] = [cx - 0.075, cy - 0.17, -0.03]
        p[4] = p[8] + [-0.004, 0.004, 0]
    if pose == "snap_ready":                       # thumb tip pressed on the middle fingertip
        m = p[9]
        p[10] = m + [0, -seg, -0.01]
        p[11] = m + [-0.012, -1.6 * seg, -0.035]
        p[12] = m + [-0.03, -1.8 * seg, -0.06]
        p[3] = [cx - 0.06, cy - 0.17, -0.03]
        p[4] = p[12] + [-0.004, 0.004, 0]
    c = p[[0, 5, 9, 13, 17], :2].mean(axis=0)
    p[:, :2] = c + (p[:, :2] - c) * k
    return p


class DemoHand:
    """A simulated hand that summons, moves, charges and throws, for testing without a webcam."""

    def __init__(self):
        self.t0 = None

    def landmarks(self, now):
        if self.t0 is None:
            self.t0 = now
        t = (now - self.t0) % 14.0
        if t < 1.0:
            return None
        if t < 6.0:                                   # open palm: summon, then drift in a loop
            a = (t - 1.0) * 0.9
            return make_hand("open", 0.55 + 0.12 * math.sin(a), 0.80 + 0.04 * math.cos(a * 1.3))
        if t < 8.5:                                   # pinch: charge the core
            return make_hand("pinch", 0.55, 0.80)
        if t < 9.2:                                   # open again
            return make_hand("open", 0.55, 0.80)
        if t < 9.5:                                   # fast throw to the left
            k = (t - 9.2) / 0.3
            return make_hand("open", 0.55 - 0.45 * k, 0.80)
        return None


class GpuMonitor(threading.Thread):
    """Polls nvidia-smi once a second (it ships with the NVIDIA driver)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.exe = shutil.which("nvidia-smi")
        self.util = self.mem = self.gpu_name = None
        self.running = self.exe is not None

    def run(self):
        flags = 0x08000000 if sys.platform.startswith("win") else 0
        while self.running:
            try:
                out = subprocess.run([self.exe, "--query-gpu=utilization.gpu,memory.used,name",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                     timeout=3, creationflags=flags).stdout.strip().splitlines()
                if out:
                    u, m, n = [x.strip() for x in out[0].split(",", 2)]
                    self.util, self.mem, self.gpu_name = float(u), float(m), n
            except Exception:                            # noqa: BLE001
                pass
            time.sleep(1.0)


# ====================================================================== the app
def build_app(args):
    from panda3d.core import loadPrcFileData
    prc = [f"win-size {args.width} {args.height}", "window-title QUANTIX 3D PROTOTYPE",
           "sync-video #f", "audio-library-name null", "framebuffer-multisample 1",
           "multisamples 4", "textures-power-2 none", "show-frame-rate-meter #f"]
    if args.fps > 0:
        # cap the frame rate: an uncapped loop (200+ FPS) steals CPU time from MediaPipe
        prc += ["clock-mode limited", f"clock-frame-rate {args.fps}"]
    if args.headless:
        prc += ["window-type offscreen", "load-display p3headlessgl"]
    loadPrcFileData("", "\n".join(prc))
    return QuantixProto(args)


try:
    from direct.showbase.ShowBase import ShowBase as _ShowBase
except ImportError:                                       # panda3d missing: explained in main()
    _ShowBase = object


class QuantixProto(_ShowBase):
    def __init__(self, args):
        from direct.filter.FilterManager import FilterManager
        from direct.gui.OnscreenText import OnscreenText
        from panda3d.core import (ColorBlendAttrib, FrameBufferProperties, PTA_LVecBase3f,
                                  Shader, Texture, TextNode, TransparencyAttrib, AntialiasAttrib)
        super().__init__()
        self.args = args
        if args.fps > 0:                     # set directly: the clock exists before our settings load
            from panda3d.core import ClockObject
            clk = ClockObject.getGlobalClock()
            clk.setMode(ClockObject.MLimited)
            clk.setFrameRate(args.fps)
        self.quality = "HIGH"
        self.disableMouse()
        self.setBackgroundColor(0, 0, 0, 1)
        self.camLens.setFov(60)
        self.camLens.setAspectRatio(args.width / args.height)
        self.accept('window-event', self._on_window)
        self.camLens.setNearFar(0.5, 200)
        self.cam.setPos(0, 0, 0)
        self.render.setAntialias(AntialiasAttrib.MMultisample)
        self.frame_w, self.frame_h = 1280, 720
        sh = lambda vs, fs: Shader.make(Shader.SL_GLSL, vs, fs)           # noqa: E731
        self._sh = sh

        # ---------------------------------------------------- webcam backdrop
        self.cam_tex = Texture("webcam")
        self.cam_tex.setup2dTexture(self.frame_w, self.frame_h, Texture.T_unsigned_byte, Texture.F_rgb)
        self.cam_tex.setRamImage(np.full((self.frame_h, self.frame_w, 3), 20, np.uint8).tobytes())
        self.backdrop = self.render.attachNewNode(geometry.quad("backdrop"))
        far = 60.0
        hx = far * math.tan(math.radians(self.camLens.getHfov() / 2))
        hz = far * math.tan(math.radians(self.camLens.getVfov() / 2))
        self.backdrop.setPos(0, far, 0)
        self.backdrop.setScale(hx, 1, hz)
        self.backdrop.setShader(sh(S.LIT_VS, S.BACKDROP_FS))
        self.backdrop.setShaderInput("cam", self.cam_tex)
        self.backdrop.setShaderInput("exposure", 1.0)
        self.backdrop.setDepthWrite(False)
        self.backdrop.setBin("background", 0)

        # ---------------------------------------------------- energy core
        self.core = self.render.attachNewNode("core-root")
        self.plasma = self.core.attachNewNode(geometry.sphere("plasma", 64, 128))
        self.plasma.setShader(sh(S.LIT_VS, S.PLASMA_FS))
        self.shell = self.core.attachNewNode(geometry.sphere("shell", 48, 96, radius=1.16))
        self.shell.setShader(sh(S.LIT_VS, S.SHELL_FS))
        self.shell.setTransparency(TransparencyAttrib.MAlpha)
        self.shell.setDepthWrite(False)
        self.shell.setBin("transparent", 10)
        # three rings: brushed titanium, mirror chrome, frosted glass
        self.rings = []
        specs = [(1.55, 0.055, (0.62, 0.64, 0.68), 1.0, 0.32, 0, (0.3, 0.9, 2.2), 1.2, 36),
                 (1.90, 0.035, (0.95, 0.95, 0.97), 1.0, 0.06, 0, (1.6, 0.8, 2.4), -0.8, 18),
                 (2.30, 0.075, (0.70, 0.85, 1.00), 0.0, 0.05, 1, (0.3, 1.2, 2.6), 0.5, 48)]
        for i, (R, r, base, met, rough, glass, glow, spd, dashes) in enumerate(specs):
            pivot = self.core.attachNewNode(f"ring-pivot-{i}")
            ring = pivot.attachNewNode(geometry.torus(f"ring-{i}", R, r))
            ring.setShader(sh(S.LIT_VS, S.RING_FS))
            for k, v in (("base_color", base), ("metallic", met), ("roughness", rough),
                         ("glass", float(glass)), ("glow_color", glow), ("glow_speed", spd),
                         ("dashes", float(dashes))):
                ring.setShaderInput(k, v)
            if glass:
                ring.setTransparency(TransparencyAttrib.MAlpha)
                ring.setDepthWrite(False)
                ring.setBin("transparent", 20)
            self.rings.append((pivot, ring))
        # GPU particles: one quad, drawn N times by the GPU (hardware instancing)
        self.parts = self.core.attachNewNode(geometry.quad("particle"))
        self.parts.setShader(sh(S.PARTICLE_VS, S.PARTICLE_FS))
        self.parts.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne,
                                                   ColorBlendAttrib.OOne))
        self.parts.setDepthWrite(False)
        self.parts.setBin("fixed", 30)
        self.parts.node().setBounds(__import__("panda3d.core", fromlist=["OmniBoundingVolume"]).OmniBoundingVolume())
        self.parts.node().setFinal(True)
        self._set_particles(QUALITY[self.quality]["particles"])
        # shock rings (pulses / throws)
        self.shocks = []
        for i in range(6):
            q = self.render.attachNewNode(geometry.quad(f"shock-{i}"))
            q.setShader(sh(S.LIT_VS, S.SHOCK_FS))
            q.setShaderInput("k", 1.0)
            q.setShaderInput("color", (0.4, 1.1, 2.6))
            q.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne, ColorBlendAttrib.OOne))
            q.setDepthWrite(False)
            q.setBin("fixed", 40)
            q.hide()
            self.shocks.append([q, -10.0])
        self.seen_shock = set()
        # hand landmark dots
        self.hand_pts = PTA_LVecBase3f.emptyArray(21)
        self.hand = self.render.attachNewNode(geometry.quad("hand"))
        self.hand.setShader(sh(S.HAND_VS, S.HAND_FS))
        self.hand.setShaderInput("pts", self.hand_pts)
        self.hand.setShaderInput("size", 0.06)
        self.hand.setShaderInput("alpha", 0.0)
        self.hand.setInstanceCount(21)
        self.hand.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne, ColorBlendAttrib.OOne))
        self.hand.setDepthWrite(False)
        self.hand.setBin("fixed", 50)
        self.hand.node().setBounds(__import__("panda3d.core", fromlist=["OmniBoundingVolume"]).OmniBoundingVolume())
        self.hand.node().setFinal(True)
        self.show_hand = True
        # finger snap -> message card
        from panda3d.core import CardMaker
        self.snap = SnapDetector()
        self.snap2 = SnapDetector()          # the second hand can snap too
        self.msg_t0 = -10.0
        self.msg_root = self.aspect2d.attachNewNode("snap-message")
        cm = CardMaker("msg-card")
        cm.setFrame(-0.62, 0.62, -0.13, 0.13)
        card = self.msg_root.attachNewNode(cm.generate())
        card.setColor(0.03, 0.05, 0.09, 0.62)
        card.setTransparency(TransparencyAttrib.MAlpha)
        cm2 = CardMaker("msg-line")
        cm2.setFrame(-0.5, 0.5, -0.0025, 0.0025)
        line = self.msg_root.attachNewNode(cm2.generate())
        line.setPos(0, 0, -0.045)
        line.setColor(0.55, 0.8, 1.0, 0.9)
        line.setTransparency(TransparencyAttrib.MAlpha)
        self.msg_text = OnscreenText(text="Y O U   A R E   S E E I N G   A V I", pos=(0, 0.01), scale=0.062,
                                     fg=(0.95, 0.97, 1.0, 1), parent=self.msg_root, mayChange=False)
        self.msg_sub = OnscreenText(text="Q U A N T I X   -   S N A P   R E C O G N I S E D", pos=(0, -0.095),
                                    scale=0.028, fg=(0.55, 0.8, 1.0, 1), parent=self.msg_root, mayChange=False)
        self.msg_root.setTransparency(TransparencyAttrib.MAlpha)
        self.msg_root.setPos(0, 0, 0.55)
        self.msg_root.hide()
        self.snap_shock = None

        # ---------------------------------------------------- post-processing (HDR)
        fb = FrameBufferProperties()
        fb.setFloatColor(True)
        fb.setRgbaBits(16, 16, 16, 16)
        self.fm = FilterManager(self.win, self.cam)
        self.scene_tex = Texture("scene")
        self.final = self.fm.renderSceneInto(colortex=self.scene_tex, fbprops=fb)
        if self.final is None:
            raise RuntimeError("This GPU / driver could not create the HDR render target.")
        tex = {k: Texture(k) for k in ("bright", "b1h", "b1v", "b2h", "b2v")}
        q = self.fm.renderQuadInto("bright", div=2, colortex=tex["bright"], fbprops=fb)
        q.setShader(sh(S.QUAD_VS, S.BRIGHT_FS))
        q.setShaderInput("src", self.scene_tex)
        q.setShaderInput("threshold", 1.0)
        chain = [("b1h", "bright", 4, (1, 0)), ("b1v", "b1h", 4, (0, 1)),
                 ("b2h", "b1v", 8, (1, 0)), ("b2v", "b2h", 8, (0, 1))]
        for name, src, div, d in chain:
            q = self.fm.renderQuadInto(name, div=div, colortex=tex[name], fbprops=fb)
            q.setShader(sh(S.QUAD_VS, S.BLUR_FS))
            q.setShaderInput("src", tex[src])
            q.setShaderInput("dir", d)
        self.final.setShader(sh(S.QUAD_VS, S.COMPOSITE_FS))
        self.final.setShaderInput("scene", self.scene_tex)
        self.final.setShaderInput("bloom1", tex["b1v"])
        self.final.setShaderInput("bloom2", tex["b2v"])
        self.final.setShaderInput("bloom_strength", QUALITY[self.quality]["bloom"])
        self.final.setShaderInput("time", 0.0)
        self.final.setShaderInput("grain", 0.025)
        self.bloom_on = True

        # ---------------------------------------------------- QUANTIX logic (existing code)
        self.engine = GestureEngine(self.frame_w, self.frame_h)
        self.energy = EnergySystem(self.frame_w, self.frame_h)
        self.demo = DemoHand() if args.demo else None
        self.pipe = None
        self.cam_dev = None
        self.assigner = None
        self.last_seq = 0
        self.track_times = []
        self.infer_ms = None
        if not args.demo and not args.headless and not args.no_camera:
            self._start_camera()

        # ---------------------------------------------------- HUD + metrics
        self.hud = OnscreenText(text="", pos=(-1.72, 0.92), scale=0.035, fg=(0.85, 0.9, 1, 1),
                                align=TextNode.ALeft, mayChange=True)
        self.title = OnscreenText(text="Q U A N T I X   -   3 D   P R O T O T Y P E", pos=(0, 0.92),
                                  scale=0.04, fg=(0.9, 0.95, 1, 0.9), mayChange=False)
        self.show_hud = True
        self.render_gpu = self.win.getGsg().getDriverRenderer()
        print(f"Rendering on: {self.render_gpu}")
        self.frame_times = []
        self.metrics_t = time.perf_counter()
        self.gpu = GpuMonitor()
        if self.gpu.running and not args.headless:
            self.gpu.start()
        self.metrics_path = HERE / "metrics_v2.csv"
        self._metrics_file = None
        if not args.headless and not args.no_camera:
            new = not self.metrics_path.exists()
            self._metrics_file = open(self.metrics_path, "a", newline="")
            self._metrics = csv.writer(self._metrics_file)
            if new:
                self._metrics.writerow(["time", "quality", "render_fps", "frame_ms_avg", "frame_ms_max",
                                        "tracking_fps", "mediapipe_ms", "nvidia_util_pct", "nvidia_mem_mb",
                                        "nvidia_name", "core_state", "resolution", "render_gpu", "fps_cap"])
                self._metrics_file.flush()

        for key, fn in (("escape", self.userExit), ("q", self.userExit), ("h", self._toggle_hud),
                        ("n", lambda: self.show_snap_message(None)),
                        ("l", self._toggle_hand), ("b", self._toggle_bloom), ("d", self._toggle_demo),
                        ("1", lambda: self._set_quality("HIGH")), ("2", lambda: self._set_quality("MEDIUM")),
                        ("f", self._toggle_fullscreen), ("s", self._screenshot)):
            self.accept(key, fn)
        self.t_start = time.perf_counter()
        self.sim_now = None                     # headless tests drive their own clock
        self.taskMgr.add(self._frame, "quantix-frame")

    def _on_window(self, win):
        if win is self.win and win.getYSize() > 0:
            self.camLens.setAspectRatio(win.getXSize() / win.getYSize())
        self.windowEvent(win)

    # ------------------------------------------------------------------ setup helpers
    def _set_particles(self, n):
        self.parts.setInstanceCount(n)
        self.n_particles = n

    def _start_camera(self):
        try:
            from camera import Camera
            from pipeline import DetectPipeline
            from tracker import HandAssigner, HandTracker
            self.tracker = HandTracker(num_hands=2)
            self.cam_dev = Camera(config.CAMERA_INDEX, config.CAMERA_WIDTH, config.CAMERA_HEIGHT,
                                  config.CAMERA_FPS)
            if not self.cam_dev.start():
                raise RuntimeError(self.cam_dev.error or "camera did not start")
            self.assigner = HandAssigner()
            self.pipe = DetectPipeline(self.cam_dev, self.tracker, None, config.MIRROR,
                                       time.perf_counter(), want_face=lambda: False)
            print(f"Camera {self.cam_dev.width}x{self.cam_dev.height} {self.cam_dev.backend}")
        except Exception as exc:                                # noqa: BLE001
            print(f"[camera] {exc!r} -> demo hand instead (press D to toggle)")
            self.pipe = None
            self.demo = DemoHand()

    # ------------------------------------------------------------------ keys
    def _toggle_hud(self):
        self.show_hud = not self.show_hud
        for t in (self.hud, self.title):
            (t.show if self.show_hud else t.hide)()

    def _toggle_hand(self):
        self.show_hand = not self.show_hand

    def _toggle_bloom(self):
        self.bloom_on = not self.bloom_on
        self.final.setShaderInput("bloom_strength", QUALITY[self.quality]["bloom"] if self.bloom_on else 0.0)

    def _toggle_demo(self):
        self.demo = None if self.demo else DemoHand()

    def _set_quality(self, q):
        self.quality = q
        self._set_particles(QUALITY[q]["particles"])
        if self.bloom_on:
            self.final.setShaderInput("bloom_strength", QUALITY[q]["bloom"])

    def _toggle_fullscreen(self):
        from panda3d.core import WindowProperties
        wp = WindowProperties()
        wp.setFullscreen(not self.win.getProperties().getFullscreen())
        self.win.requestProperties(wp)

    def _screenshot(self):
        d = HERE / "captures"
        d.mkdir(exist_ok=True)
        name = self.screenshot(namePrefix=str(d / "proto"), defaultFilename=True)
        print(f"Screenshot: {name}")

    # ------------------------------------------------------------------ mapping
    def to_world(self, x, y, depth=DEPTH):
        """Frame pixel (x, y) -> 3D point at `depth` that projects onto that pixel."""
        tx = math.tan(math.radians(self.camLens.getHfov() / 2))
        tz = math.tan(math.radians(self.camLens.getVfov() / 2))
        xn = x / self.frame_w * 2 - 1
        yn = 1 - y / self.frame_h * 2
        return (xn * depth * tx, depth, yn * depth * tz)

    def px_to_world(self, px, depth=DEPTH):
        tz = math.tan(math.radians(self.camLens.getVfov() / 2))
        return px / (self.frame_h / 2) * depth * tz

    # ------------------------------------------------------------------ per frame
    def upload_frame(self, frame):
        h, w = frame.shape[:2]
        if (w, h) != (self.frame_w, self.frame_h):
            from panda3d.core import Texture
            self.frame_w, self.frame_h = w, h
            self.cam_tex.setup2dTexture(w, h, Texture.T_unsigned_byte, Texture.F_rgb)
            self.engine = GestureEngine(w, h)
            self.energy = EnergySystem(w, h)
        self.cam_tex.setRamImage(np.ascontiguousarray(frame).tobytes())   # BGR = Panda's own order

    def show_snap_message(self, at_px):
        self.msg_t0 = getattr(self, "_last_now", None) or time.perf_counter()
        if self.sim_now is not None:
            self.msg_t0 = self.sim_now
        if at_px is not None:                   # a shock ring where the fingers snapped
            self.snap_shock = (at_px, self.msg_t0)
        print("Snap! -> YOU ARE SEEING AVI")

    def _update_message(self, now):
        k = now - self.msg_t0
        if k < 0 or k > 3.0:
            self.msg_root.hide()
            return
        self.msg_root.show()
        a = min(1.0, k / 0.25) * min(1.0, (3.0 - k) / 0.6)
        e = 1 - (1 - min(1.0, k / 0.35)) ** 3
        self.msg_root.setScale(0.88 + 0.12 * e)
        self.msg_root.setAlphaScale(a)

    def step(self, landmarks, second, now, dt):
        if self.snap.update(landmarks, now, self.frame_w, self.frame_h):
            mx, my = landmarks[12][0] * self.frame_w, landmarks[12][1] * self.frame_h
            self.show_snap_message((mx, my))
        if second is not None and self.snap2.update(second, now, self.frame_w, self.frame_h):
            self.show_snap_message((second[12][0] * self.frame_w, second[12][1] * self.frame_h))
        gf = self.engine.update(landmarks, now=now)
        self.energy.update(gf, second, now, gf.events, enabled=True)
        self.gf = gf
        self._update_scene(gf, now, dt)

    def _frame(self, task):
        now = self.sim_now if self.sim_now is not None else time.perf_counter()
        dt = getattr(self, "_last_now", None)
        dt = 1 / 60 if dt is None else min(max(now - dt, 1e-4), 0.1)
        self._last_now = now
        landmarks = second = None
        fresh = False
        if self.pipe is not None and self.demo is None:
            res = self.pipe.get(self.last_seq, timeout=0.0)
            if res is not None:
                self.last_seq, frame, hands, _face, arrived, t_det, infer = res
                self.upload_frame(frame)
                p, s2 = self.assigner.split(hands)
                landmarks = p.landmarks if p else None
                second = s2.landmarks if s2 else None
                self.infer_ms = infer
                self.track_times.append(now)
                fresh = True
        elif self.demo is not None:
            landmarks = self.demo.landmarks(now)
            fresh = True
        if fresh:
            self.step(landmarks, second, t_det if (self.pipe is not None and self.demo is None) else now, dt)
        else:                                   # between camera frames: keep animating smoothly
            self._update_scene(getattr(self, "gf", None), now, dt)
        self._metrics_tick(now, dt)
        return task.cont

    def _update_scene(self, gf, now, dt):
        en = self.energy
        t = now - self.t_start
        cam_pos = (0.0, 0.0, 0.0)
        visible = en.core_visible
        inten = float(np.clip(en.scale, 0.0, 1.3)) if visible else 0.0
        # glide the 3D core towards the logic position (smooth between camera frames)
        target = np.array(self.to_world(*en.pos))
        cur = getattr(self, "_core_pos", None)
        cur = target if cur is None or np.linalg.norm(target - cur) > 6 else cur + (target - cur) * min(1.0, dt * 25)
        self._core_pos = cur
        cp = tuple(float(v) for v in cur)
        r_px = config.CORE_RADIUS * en.palm
        rw = max(self.px_to_world(r_px), 1e-3)
        self.core.setPos(*cp)
        self.core.setScale(rw * max(inten, 1e-3))
        if inten <= 0.01:
            self.core.hide()
        else:
            self.core.show()
        charge = float(en.charge)
        common = {"time": t, "intensity": min(inten, 1.0), "cam_pos": cam_pos, "charge": charge}
        for k in ("time", "charge", "intensity", "cam_pos"):
            self.plasma.setShaderInput(k, common[k])
        for k in ("time", "intensity", "cam_pos"):
            self.shell.setShaderInput(k, common[k])
        self.shell.setShaderInput("core_pos", cp)
        core_power = float((6.0 + 18.0 * charge) * min(inten, 1.0) * rw * rw * 4)
        for i, (pivot, ring) in enumerate(self.rings):
            base_tilt = [(18, 64, 0), (-52, 20, 35), (75, -30, -20)][i]
            ang = math.degrees(float(en.ring_angle[i % len(en.ring_angle)])) + math.degrees(en.ring_tilt) * (1 if i != 1 else -1)
            pivot.setHpr(base_tilt[0] + ang * (0.3 + 0.2 * i), base_tilt[1], base_tilt[2] + ang)
            for k, v in (("time", t), ("intensity", min(inten, 1.0)), ("cam_pos", cam_pos),
                         ("core_pos", cp), ("core_color", (0.35, 0.8, 1.6)),
                         ("core_power", core_power)):
                ring.setShaderInput(k, v)
        self.parts.setShaderInput("time", t)
        self.parts.setShaderInput("charge", charge)
        self.parts.setShaderInput("intensity", min(inten, 1.0) * 0.9)
        self.parts.setShaderInput("size", 0.016)
        self._update_shocks(now)
        self._update_message(now)
        self._update_hand(gf)
        self.final.setShaderInput("time", float(t))

    def _update_shocks(self, now):
        en = self.energy
        extra = [(self.snap_shock[0][0], self.snap_shock[0][1], self.snap_shock[1], 1.0)] if self.snap_shock else []
        for x, y, t0, power in list(en.shockwaves) + list(en.pulses) + extra:
            key = (round(t0, 4), round(x), round(y))
            if key in self.seen_shock:
                continue
            self.seen_shock.add(key)
            slot = min(self.shocks, key=lambda s: s[1])
            slot[1] = t0
            q = slot[0]
            q.setPos(*[float(v) for v in self.to_world(x, y, DEPTH - 0.5)])
            q.setTag("power", str(power))
        for q, t0 in self.shocks:
            k = (now - t0) / 0.8
            if 0 <= k < 1:
                q.show()
                size = self.px_to_world(config.CORE_RADIUS * en.palm) * (2 + 9 * k)
                q.setScale(size, 1, size)
                q.setShaderInput("k", k)
            else:
                q.hide()
        if len(self.seen_shock) > 200:
            self.seen_shock = set(list(self.seen_shock)[-50:])

    def _update_hand(self, gf):
        from panda3d.core import LVecBase3f
        on = self.show_hand and gf is not None and gf.pts is not None
        self.hand.setShaderInput("alpha", 0.9 if on else 0.0)
        if on:
            for i in range(21):
                x, y = gf.pts[i][0], gf.pts[i][1]
                self.hand_pts.setElement(i, LVecBase3f(*[float(v) for v in self.to_world(x, y, DEPTH - 1.0)]))

    def _metrics_tick(self, now, dt):
        wall = time.perf_counter()
        self.frame_times.append(dt)
        if wall - self.metrics_t < 1.0:
            return
        span = wall - self.metrics_t
        self.metrics_t = wall
        n = len(self.frame_times)
        fps = n / span
        avg = sum(self.frame_times) / max(n, 1) * 1000
        mx = max(self.frame_times) * 1000 if n else 0
        self.frame_times = []
        cut = wall - 1.0
        self.track_times = [x for x in self.track_times if x >= cut]
        tfps = len(self.track_times)
        g = self.gpu
        state = self.energy.state
        line = (f"RENDER {fps:5.1f} FPS   frame {avg:5.1f} ms (max {mx:5.1f})   "
                f"TRACKING {tfps if self.pipe and not self.demo else '--'} FPS   "
                f"MediaPipe {('%.0f ms' % self.infer_ms) if self.infer_ms else '--'}\n"
                f"DRAWING ON: {self.render_gpu}\n"
                f"NVIDIA load {('%.0f%%' % g.util) if g.util is not None else '--'}   "
                f"VRAM {('%.0f MB' % g.mem) if g.mem is not None else '--'}   "
                f"{g.gpu_name or 'nvidia-smi not found'}\n"
                f"QUALITY {self.quality} ({self.n_particles} particles)   CORE {state}   "
                f"CHARGE {int(self.energy.charge * 100)}%   {'DEMO HAND' if self.demo else 'WEBCAM'}")
        self.hud.setText(line)
        if self._metrics_file is not None:
            self._metrics.writerow([time.strftime("%H:%M:%S"), self.quality, f"{fps:.1f}", f"{avg:.2f}",
                                    f"{mx:.2f}", tfps if self.pipe and not self.demo else "",
                                    f"{self.infer_ms:.1f}" if self.infer_ms else "",
                                    g.util if g.util is not None else "", g.mem if g.mem is not None else "",
                                    g.gpu_name or "", state, f"{self.win.getXSize()}x{self.win.getYSize()}",
                                    self.render_gpu, self.args.fps])
            self._metrics_file.flush()

    def userExit(self):
        if self.pipe is not None:
            self.pipe.stop()
        if self.cam_dev is not None:
            self.cam_dev.stop()
        self.gpu.running = False
        if self._metrics_file is not None:
            self._metrics_file.close()
        super().userExit()


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="QUANTIX 3D prototype (Panda3D)")
    p.add_argument("--demo", action="store_true", help="simulated hand instead of the webcam")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--headless", action="store_true", help="offscreen (tests only)")
    p.add_argument("--fps", type=int, default=60, help="render frame-rate cap (0 = uncapped)")
    p.add_argument("--no-camera", action="store_true", help="do not open the webcam (tests)")
    return p.parse_args(argv)


def main(argv=None):
    try:
        import panda3d  # noqa: F401
    except ImportError:
        print("Panda3D is not installed in this Python. Install it with:\n"
              "  ..\\.venv\\Scripts\\python.exe -m pip install panda3d")
        return 1
    app = build_app(parse_args(argv))
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
