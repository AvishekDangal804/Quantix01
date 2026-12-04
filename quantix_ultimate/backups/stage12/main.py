"""
QUANTIX ULTIMATE - Stage 10 NEXUS: cinematic virtual computer (camera-based).
Stage 10 adds voice commands, PC LINK (hand = real mouse), repulsor blast,
two-hand hologram, time freeze, a gesture guide and faster tracking.

    ..\\.venv\\Scripts\\python.exe main.py            normal mode
    ..\\.venv\\Scripts\\python.exe main.py --mode demo
    ..\\.venv\\Scripts\\python.exe main_stage7.py     the previous Stage 7 app

Keys: Q/Esc quit   SPACE skip boot   M mode   C clean UI   H hints   K keyboard
      1-6 open/close windows   R reset objects   L reset layout   F fullscreen   E energy
      V visor scan (same as winking one eye)
      J sci-fi environment   Y gravity / zero-g   Z particle lab (swarm, galaxy, smoke)
      X dragon fire   B blast   G hologram   T time freeze   P PC LINK (also F8)   N voice on/off
      U gesture guide   S screenshot
"""

import argparse
import datetime
import sys
import time

import cv2
import numpy as np

import config
import fx as fx_mod
import gestures
import scene as scene_mod
from apps import ALL_APPS, TextBuffer
from boot import Boot
from camera import Camera, FPSCounter
from energy import EnergySystem
from fx_energy import EnergyRenderer
from face import WinkDetector
from visor import Visor
from nexus_hud import draw_pc_link, draw_tutorial, draw_voice_strip
from pc_control import DryBackend, PCLink
from powers import DragonFire, Hologram, RepulsorBlast, TimeFreeze
from environment import Environment
from particles_sim import ParticleLab
from physics import PhysicsWorld
from dock import ENTRIES as DOCK_ENTRIES, Dock
from hud import HUD
from sound import SoundFX
from ui_kit import TextRenderer
from windows import WindowManager

WINDOW_TITLES = dict(DOCK_ENTRIES)


class Ctx:
    """Everything an app may use, passed to windows on each frame."""

    def __init__(self, app):
        self._app = app
        self.now = 0.0
        self.metrics = {}
        self.stats = {}
        self.max_objects = config.MAX_OBJECTS

    # live references (rebuilt when the frame size changes)
    T = property(lambda self: self._app.T)
    scene = property(lambda self: self._app.scene)
    wm = property(lambda self: self._app.wm)
    fx = property(lambda self: self._app.fx)
    text = property(lambda self: self._app.text)
    sound = property(lambda self: self._app.sound)
    settings = property(lambda self: self._app.settings)

    def toast(self, text, color=None):
        self._app.hud.toast(text, self.now, color)

    def set_mode(self, name):
        self._app.set_mode(name, self.now)

    def apply_smoothing(self, name):
        self._app.apply_smoothing(name)

    def replay_boot(self):
        self._app.start_boot(self.now)

    @property
    def face_available(self):
        return self._app.face_status.startswith("ON")


class App:
    def __init__(self, test_mode=False, frame_size=None, mode=None, boot=None,
                 camera_info=None, sound=None):
        self.test_mode = test_mode
        self.size = None
        self.text = TextBuffer()
        self.sound = sound if sound is not None else SoundFX(enabled=False if test_mode else None)
        self.camera_info = camera_info or "--"
        self.boot_enabled = config.BOOT_SEQUENCE if boot is None else boot
        self.settings = {
            "mode": "normal",
            "tog_clean": False, "tog_hints": config.START_HINTS,
            "tog_particles": config.START_PARTICLES, "tog_trails": config.START_TRAILS,
            "tog_skeleton": config.START_SKELETON, "tog_bloom": config.START_BLOOM,
            "tog_scan": config.START_SCANLINES, "tog_tag": config.START_GESTURE_TAG,
            "tog_sound": self.sound.enabled,
            "dwell": "NORMAL", "smoothing": "MEDIUM",
            "tog_energy": config.ENERGY_ENABLED,
            "tog_visor": config.FACE_ENABLED,
        }
        # Stage 10 NEXUS
        self.voice = None                           # VoiceControl, set by run()
        self.pc = PCLink(DryBackend() if test_mode else None)
        self.tutorial_on, self.tutorial_t = False, 0.0
        self.window_requests = []                   # handled by run(): fullscreen, pc_mini, pc_restore
        self.shot_pending = False
        self.last_shot = None
        self.last_out = None
        self.face_status = "OFF"                    # shown in the boot checks
        config.DWELL_TIME = config.DWELL_PRESETS["NORMAL"]
        self.ctx = Ctx(self)
        self.loop_fps = FPSCounter()
        self.camera_fps = None
        self.inference_ms = None
        self.latency_ms = None
        self.last_now = None
        self.grab_kind = None
        self._pending_mode = mode or ("normal" if test_mode else config.START_MODE)
        if frame_size:
            self._build(*frame_size, now=0.0)

    # ------------------------------------------------------------------ setup
    def _build(self, w, h, now):
        self.size = (w, h)
        s = h / 720.0
        self.s = s
        self.T = TextRenderer(s)
        self.hud = HUD(w, h, s, self.T)
        self.dock = Dock(s, self.hud.top_h, h - self.hud.bottom_h)
        self.workspace = (self.dock.right + int(16 * s), self.hud.top_h + int(10 * s),
                          w - int(14 * s), h - self.hud.bottom_h - int(10 * s))
        self.wm = WindowManager([cls(s) for cls in ALL_APPS], self.workspace, s)
        self.scene = scene_mod.Scene(w, h, self.workspace, now)
        if config.SCENE_START_EMPTY and not self.test_mode:
            self.scene.objects = []                 # Stage 12: a clean, empty space at start
            self.scene.selected_id = None
        self.engine = gestures.GestureEngine(w, h)
        self.apply_smoothing(self.settings["smoothing"])
        self.fx = fx_mod.FX(w, h)
        self.rings = fx_mod.EnergyRings()
        self.energy = EnergySystem(w, h)            # Stage 9: Iron Protocol
        self.energy_fx = EnergyRenderer(w, h)
        self.visor = Visor(w, h)                    # Stage 9.1: wink -> visor scan
        self.wink = WinkDetector()
        self.blast = RepulsorBlast(w, h)            # Stage 10 NEXUS powers
        self.holo = Hologram(w, h)
        self.freeze = TimeFreeze(w, h)
        self.fire = DragonFire(w, h)                # Stage 10.1: kung-fu fire
        self.fire_sound_t = -10.0
        self.env = Environment(w, h)                # Stage 11 LAB
        self.phys = PhysicsWorld(self.scene, s)
        self.lab = ParticleLab(w, h)
        self.last_face = None
        self.impact_sound_t = -10.0
        self.boot = Boot(s, self.T)
        for wid in config.START_WINDOWS:
            if wid in self.wm.windows:
                self.wm.open(wid, now - 1.0)
        self.set_mode(self._pending_mode, now, quiet=True)
        if self.boot_enabled:
            self.start_boot(now)

    def start_boot(self, now):
        model_ok = config.MODEL_PATH.exists()
        lines = [
            ("CAMERA", self.camera_info, self.camera_info not in ("--", None)),
            ("HAND MODEL", config.MODEL_PATH.name if model_ok else "MISSING", model_ok),
            ("GESTURE ENGINE", "ONE EURO + STATE MACHINE", True),
            ("INTERFACE", f"{len(self.wm.windows)} APPS", True),
            ("FACE / WINK", self.face_status, self.face_status.startswith("ON")),
            ("SOUND", "ON" if self.sound.enabled else
             ("OFF" if self.sound.available else "NO DEVICE"), self.sound.available),
        ]
        self.boot.start(now, lines)
        self.sound.play("boot")

    def set_mode(self, name, now, quiet=False):
        st = self.settings
        st["mode"] = name
        if name == "normal":
            st["tog_clean"], st["tog_hints"] = False, True
        elif name == "clean":
            st["tog_clean"], st["tog_hints"] = True, True
        elif name == "demo":
            st["tog_clean"], st["tog_hints"] = True, False
            st["tog_tag"] = config.THEME != "glass"
        elif name == "art":                 # Stage 12: calm, almost nothing on screen
            st["tog_clean"], st["tog_hints"], st["tog_tag"] = True, False, False
        if not quiet:
            self.hud.toast(f"{name.upper()} MODE", now)

    def apply_smoothing(self, name):
        mc, beta = config.SMOOTHING_PRESETS[name]
        self.engine.filter.min_cutoff = mc
        self.engine.filter.beta = beta

    # ------------------------------------------------------------------ input
    def hit_test(self, x, y):
        return self.dock.hit_test(x, y) or self.wm.hit_test(x, y) or self.scene.hit_test(x, y)

    def _activate(self, tid, point, now):
        """A button / key / dock icon was selected (dwell) or clicked (pinch)."""
        if tid.startswith("dock:"):
            wid = tid[5:]
            opened = self.wm.toggle(wid, now)
            self.sound.play("open" if opened else "close")
            self.hud.toast(f"{WINDOW_TITLES[wid]} {'OPENED' if opened else 'CLOSED'}", now)
        else:
            wid, widget = self.wm.split(tid)
            self.wm.activate(tid, self.ctx)
            if widget == "__close":
                self.sound.play("close")
            elif wid not in ("keyboard", "calc"):      # those apps play their own key sound
                self.sound.play("click")
        if point is not None:
            self.rings.emit(point[0], point[1], now)

    def handle_events(self, gf, now):
        sc, wm = self.scene, self.wm
        for name, data in gf.events:
            if name in ("select", "click"):
                kind, tid = data["target"][0], data["target"][1]
                if kind == "ui":
                    self._activate(tid, gf.cursor or data.get("point"), now)
                elif kind == "obj" and sc.select(tid):
                    o = sc.get(tid)
                    self.hud.toast(f"{scene_mod.LABELS[o.kind]} SELECTED", now)
                    self.fx.burst(o.x, o.y)
                    self.sound.play("click")
            elif name == "grab_start":
                kind, tid = data["target"][0], data["target"][1]
                self.grab_kind = kind
                if kind == "obj":
                    if sc.begin_grab(tid, data["point"]):
                        self.fx.burst(*data["point"], color=config.VIOLET, n=16)
                        self.sound.play("grab")
                elif kind == "drag":
                    wm.begin_drag(tid, data["point"])
                    self.sound.play("grab")
                elif kind == "canvas":
                    wm.focus(tid)
                    lx, ly = wm.local_point(tid, data["point"])
                    wm.windows[tid].app.on_pointer("down", lx, ly, self.ctx)
            elif name == "grab_move":
                kind, tid = data["target"][0], data["target"][1]
                if kind == "obj":
                    sc.grab_move(data["point"])
                elif kind == "drag":
                    wm.drag_to(data["point"])
                elif kind == "canvas":
                    lx, ly = wm.local_point(tid, data["point"])
                    wm.windows[tid].app.on_pointer("move", lx, ly, self.ctx)
            elif name == "grab_end":
                kind, tid = data["target"][0], data["target"][1]
                if kind == "obj":
                    sc.end_grab()
                elif kind == "drag":
                    wm.end_drag()
                elif kind == "canvas":
                    wm.windows[tid].app.on_pointer("up", 0, 0, self.ctx)
                self.grab_kind = None
            elif name == "rotate":
                sc.rotate(data["dx"], data["dy"], now)
            elif name == "zoom":
                sc.zoom(data["amount"])
            elif name == "swipe":
                if self.energy.core_visible or self.energy.shield_on:
                    continue                       # the energy core owns fast open-hand moves
                wid = wm.cycle_focus(data["direction"])
                if wid:
                    self.hud.toast(f"{WINDOW_TITLES[wid]}", now, config.VIOLET)
                    self.sound.play("swipe")
            elif name == "hand_lost":
                self.grab_kind = None

    # ------------------------------------------------------------------ frame
    def handle_energy(self, events, now):
        en = self.energy
        for e in events:
            if e == "summon":
                self.hud.toast("Q-CORE ONLINE", now)
                self.sound.play("open")
            elif e == "throw":
                self.sound.play("swipe")
                self.phys.impulse(en.pos[0], en.pos[1], 1500 * self.s, 0.4 * self.size[0])
                self.fx.burst(en.pos[0], en.pos[1], n=40)
            elif e == "pulse":
                self.sound.play("spawn")
                x, y, _, p = en.pulses[-1]
                self.fx.burst(x, y, n=60)
                self.phys.impulse(x, y, (1200 + 1600 * p) * self.s, 0.45 * self.size[0])
            elif e == "charge_full":
                self.hud.toast("CORE CHARGE 100%", now, config.VIOLET)
                self.sound.play("click")
            elif e == "shield_on":
                self.hud.toast("AEGIS FIELD ONLINE", now)
                self.sound.play("open")
            elif e == "shield_off":
                self.sound.play("close")
            elif e == "dissipate":
                self.sound.play("close")

    def visor_targets(self, gf):
        """Everything the visor can tag: real tracked hands, 3D objects and open windows."""
        out = []
        for label, pts in (("HAND // PRIMARY", gf.pts if gf is not None else None),
                           ("HAND // SECOND", self.energy.second.pts)):
            if pts is not None:
                x0, y0 = pts[:, 0].min(), pts[:, 1].min()
                out.append((label, (x0, y0, pts[:, 0].max() - x0, pts[:, 1].max() - y0)))
        for o in self.scene.objects:
            if o.dying is None:
                r = self.scene.size * o.scale * 1.2
                out.append((f"OBJ // {scene_mod.LABELS[o.kind]}", (o.x - r, o.y - r, 2 * r, 2 * r)))
        for wid, win in self.wm.windows.items():
            if self.wm.is_open(wid):
                out.append((f"WIN // {win.app.title}", win.rect(self.ctx.now)))
        if self.energy.core_visible:
            r = config.CORE_RADIUS * self.energy.palm * 1.6
            out.append(("Q-CORE", (self.energy.pos[0] - r, self.energy.pos[1] - r, 2 * r, 2 * r)))
        return out[:14]

    def trigger_visor(self, now, eye=None, eye_size=None, which="MANUAL"):
        if eye is None:
            eye = (self.size[0] * 0.5, self.size[1] * 0.35)
        self.visor.trigger(now, eye, eye_size, which, self.visor_targets(getattr(self, "gf", None)))
        self.hud.toast("VISOR SCAN", now)
        self.sound.play("swipe")

    def process(self, frame, landmarks, now, captured_at=None, second=None, score=1.0, face=None):
        """frame: mirrored BGR image. landmarks: (21, 3) normalised or None.
        second: landmarks of a second hand (Stage 9 shield) or None."""
        h, w = frame.shape[:2]
        if self.size != (w, h):
            self._build(w, h, now)
        dt = 1 / 30 if self.last_now is None else min(max(now - self.last_now, 1e-3), 0.1)
        self.last_now = now
        self.loop_fps.tick(now)
        self.ctx.now = now
        self.wm.update(now)

        gf = self.engine.update(landmarks, now=now, hit_test=self.hit_test)
        booting = self.boot.active(now)
        self.raw_frame = frame
        # Stage 10: voice commands and the global F8 key
        if self.voice is not None and not booting:
            for cmd, heard in self.voice.poll(now):
                self.command(cmd, now)
        if self.pc.hotkey_pressed():
            self.command("pc_toggle", now)
        pc_on = self.pc.active
        if not booting and not pc_on:       # ignore gestures during the start-up sequence
            self.handle_events(gf, now)
        self.gf = gf
        if pc_on:
            for e in self.pc.update(gf, now, w, h):
                if e == "click":
                    self.sound.play("click")
                elif e == "switch":
                    self.hud.toast("NEXT WINDOW", now, config.VIOLET)
                elif e == "right_click":
                    self.sound.play("click")
                    self.hud.toast("RIGHT CLICK", now, config.VIOLET)
                elif e == "task_view":
                    self.hud.toast("TASK VIEW", now, config.VIOLET)
                elif e == "desktop":
                    self.hud.toast("SHOW DESKTOP", now, config.VIOLET)
                elif e == "paused":
                    self.hud.toast("REAL MOUSE MOVED - HAND PAUSED", now, config.AMBER)
                elif e == "exit":
                    self._pc_stopped(now)
        self.energy.shield_block = self.holo.active or self.fire.firing
        en_events = self.energy.update(gf, second, now, gf.events,
                                       enabled=(self.settings["tog_energy"] and not booting and not pc_on
                                                and not self.fire.firing),
                                       score=score)
        self.handle_energy(en_events, now)
        fe = self.fire.detect(gf, self.energy.second, now,
                              blocked=booting or pc_on or self.holo.active)
        if fe == "start":
            self._on_fire(now)
        if self.fire.firing and now - self.fire_sound_t > 1.2:
            self.sound.play("fire")
            self.fire_sound_t = now
        self.fire.update(dt, now)
        if not booting and not pc_on and self.blast.detect(
                gf, now, blocked=self.energy.core_visible or self.energy.shield_on):
            self._on_blast(now)
        self.holo.update(gf, self.energy.second, dt, now, blocked=pc_on)
        if self.settings["tog_visor"] and not booting:
            eye = self.wink.update(face, now)
            if eye is not None and not self.visor.active:
                which = "LEFT EYE" if eye[0] < self.size[0] / 2 else "RIGHT EYE"   # as seen on screen
                self.trigger_visor(now, eye, face.eye_size, which)

        v = self.wm.view
        ht = gf.hover_target
        v.hover = ht[1] if (ht is not None and ht[0] == "ui") else None
        v.dwell = gf.dwell_target[1] if (gf.dwell_target and gf.dwell_target[0] == "ui") else None
        v.progress = gf.dwell_progress

        self.scene.update(dt, now)
        self.last_face = face
        frozen = self.freeze.active(now)
        if not frozen:
            self.phys.update(dt, now)
            self.lab.update(gf, dt, now)
            if self.fire.firing and self.phys.on:              # the flame blows objects away
                a, b = self.fire.src
                m = (a + b) / 2
                self.phys.impulse(m[0], m[1], 2200 * self.s * dt, 0.5 * w)
        for x, y, spd in self.phys.take_impacts():
            self.fx.burst(x, y, n=int(min(30, spd / (40 * self.s))))
            if now - self.impact_sound_t > 0.08:
                self.sound.play("grab")
                self.impact_sound_t = now
        if not frozen:
            self.fx.update(dt)
        self._metrics(gf)
        out = self.render(self.freeze.background(frame, now), gf, now)
        self.last_out = out
        if self.shot_pending:
            self._save_screenshot(out, now)
        if captured_at is not None:
            self.latency_ms = (time.perf_counter() - captured_at) * 1000.0
        return out

    # ------------------------------------------------------------------ Stage 10 NEXUS
    def _on_blast(self, now):
        x, y = self.blast.blasts[-1][:2]
        if self.phys.on:
            self.phys.impulse(x, y, 2600 * self.s, 0.6 * self.size[0])
        else:
            self.blast.push_objects(self.scene, x, y)
        self.fx.burst(x, y, n=90)
        self.rings.emit(x, y, now, radius=90)
        self.energy.armed = False                    # the open hand must not also summon
        self.hud.toast("REPULSOR BLAST", now)
        self.sound.play("spawn")

    def _on_fire(self, now):
        if self.energy.drop_shield(now):
            pass                                     # the shield turns into fire
        self.energy.dismiss(now)
        self.energy.armed = False
        self.blast.shake_until = now + 0.35
        self.hud.toast("DRAGON FLAME", now, config.AMBER)
        self.sound.play("blast")
        self.sound.play("fire")
        self.fire_sound_t = now

    def _pc_stopped(self, now):
        self.hud.toast("PC LINK OFF", now, config.AMBER)
        self.sound.play("close")
        self.window_requests.append("pc_restore")

    def _save_screenshot(self, img, now):
        self.shot_pending = False
        if self.test_mode:
            self.last_shot = "test"
            return
        try:
            config.CAPTURES_DIR.mkdir(exist_ok=True)
            name = datetime.datetime.now().strftime("QUANTIX_%Y%m%d_%H%M%S.png")
            path = config.CAPTURES_DIR / name
            cv2.imwrite(str(path), img)
            self.last_shot = str(path)
            self.hud.toast(f"SAVED captures/{name}", now, config.GREEN)
            print(f"Screenshot saved: {path}")
        except Exception as exc:                     # noqa: BLE001
            self.hud.toast("SCREENSHOT FAILED", now, config.AMBER)
            print(f"Screenshot failed: {exc!r}")

    def _palm_or_center(self):
        gf = getattr(self, "gf", None)
        if gf is not None and gf.center is not None:
            return gf.center[0], gf.center[1]
        return self.size[0] * 0.55, self.size[1] * 0.55

    def command(self, cmd, now):
        """One entry point for voice commands and the new keys."""
        st, en, pc = self.settings, self.energy, self.pc
        toast = lambda t, c=None: self.hud.toast(t, now, c)          # noqa: E731
        if cmd.startswith("open:"):
            wid = cmd[5:]
            if wid in self.wm.windows:
                if not self.wm.is_open(wid):
                    self.wm.open(wid, now)
                self.wm.focus(wid)
                self.sound.play("open")
                toast(f"{WINDOW_TITLES.get(wid, wid.upper())} OPENED")
        elif cmd == "close_all":
            for wid in list(self.wm.windows):
                if self.wm.is_open(wid):
                    self.wm.toggle(wid, now)
            self.sound.play("close")
            toast("ALL WINDOWS CLOSED")
        elif cmd.startswith("mode:"):
            self.set_mode(cmd[5:], now)
        elif cmd == "summon":
            if not st["tog_energy"]:
                st["tog_energy"] = True
            x, y = self._palm_or_center()
            if en.force_summon(now, (x, y - config.CORE_HOVER_OFFSET * en.palm)):
                self.handle_energy(["summon"], now)
        elif cmd == "dismiss":
            if en.dismiss(now):
                self.sound.play("close")
        elif cmd == "shield":
            x, y = self.size[0] * 0.5, self.size[1] * 0.5
            if en.force_shield(now, (x, y), self.size[1] * 0.36, config.VOICE_SHIELD_SECONDS):
                self.handle_energy(["shield_on"], now)
        elif cmd == "shield_off":
            if en.drop_shield(now):
                self.handle_energy(["shield_off"], now)
        elif cmd == "visor":
            if not self.visor.active:
                self.trigger_visor(now)
        elif cmd == "blast":
            x, y = self._palm_or_center()
            self.blast.fire(x, y, now)
            self._on_blast(now)
        elif cmd == "fire":
            if not self.fire.firing:
                gf = getattr(self, "gf", None)
                if gf is not None and gf.center is not None and self.energy.second.center is not None:
                    src = (gf.center[:2], self.energy.second.center[:2])
                else:
                    cx, cy = self._palm_or_center()
                    src = ((cx - 90 * self.s, cy), (cx + 90 * self.s, cy))
                self.fire.start(now, src)
                self._on_fire(now)
        elif cmd in ("hologram", "hologram_off"):
            on = self.holo.toggle(now, on=False if cmd == "hologram_off" else None)
            self.sound.play("open" if on else "close")
            toast("HOLOGRAM ONLINE - RAISE BOTH HANDS" if on else "HOLOGRAM OFF")
        elif cmd == "env":
            on = self.env.toggle(now)
            toast("SCI-FI ENVIRONMENT " + ("ON" if on else "OFF"))
            self.sound.play("open" if on else "close")
        elif cmd in ("gravity", "zerog", "physics_off", "physics_cycle"):
            if cmd == "physics_cycle":
                mode = self.phys.cycle()
            else:
                mode = self.phys.set_mode({"gravity": "GRAVITY", "zerog": "ZERO-G", "physics_off": "OFF"}[cmd])
            toast(f"PHYSICS: {mode}" + ("  - PINCH, MOVE, LET GO TO THROW" if mode != "OFF" else ""))
            self.sound.play("spawn" if mode != "OFF" else "close")
        elif cmd in ("swarm", "galaxy", "smoke", "particles_off", "particles_cycle"):
            if cmd == "particles_cycle":
                mode = self.lab.cycle()
            else:
                mode = self.lab.set_mode({"swarm": "SWARM", "galaxy": "GALAXY", "smoke": "SMOKE",
                                          "particles_off": "OFF"}[cmd])
            toast(f"PARTICLE LAB: {mode}")
            self.sound.play("open" if mode != "OFF" else "close")
        elif cmd == "freeze":
            if self.freeze.active(now):
                self.freeze.stop(now)
            else:
                self.freeze.start(getattr(self, "raw_frame", np.zeros((self.size[1], self.size[0], 3), np.uint8)), now)
                self.sound.play("boot")
        elif cmd == "unfreeze":
            self.freeze.stop(now)
        elif cmd in ("pc_on", "pc_off", "pc_toggle"):
            want = (not pc.active) if cmd == "pc_toggle" else (cmd == "pc_on")
            if want and not pc.active:
                pc.start(now)
                self.tutorial_on = False
                self.hud.toast("PC LINK ON - YOUR HAND IS THE MOUSE", now, config.GREEN)
                self.sound.play("open")
                self.window_requests.append("pc_mini")
            elif not want and pc.active:
                pc.stop()
                self._pc_stopped(now)
        elif cmd == "pc_click":
            pc.left_click()
        elif cmd == "pc_right_click":
            pc.right_click()
        elif cmd == "pc_double_click":
            pc.double_click()
        elif cmd in ("pc_scroll_up", "pc_scroll_down"):
            pc.scroll(5 if cmd == "pc_scroll_up" else -5)
        elif cmd.startswith("key:"):
            pc.shortcut(cmd[4:])
            toast(cmd[4:].replace("_", " ").upper(), config.VIOLET)
        elif cmd.startswith("app:"):
            ok = pc.open_app(cmd[4:])
            toast(f"OPENING {cmd[4:].upper()}" if ok else "APP NOT FOUND", config.VIOLET if ok else config.AMBER)
        elif cmd == "pc_switch":
            pc.alt_tab()
            toast("NEXT WINDOW", config.VIOLET)
        elif cmd == "pc_desktop":
            pc.show_desktop()
        elif cmd in ("vol_up", "vol_down", "vol_mute"):
            pc.volume({"vol_up": "up", "vol_down": "down", "vol_mute": "mute"}[cmd])
            toast({"vol_up": "VOLUME UP", "vol_down": "VOLUME DOWN", "vol_mute": "MUTE"}[cmd])
        elif cmd == "media_play":
            pc.media("play")
            toast("PLAY / PAUSE")
        elif cmd == "media_next":
            pc.media("next")
            toast("NEXT TRACK")
        elif cmd in ("bright_up", "bright_down"):
            b = pc.set_brightness(20 if cmd == "bright_up" else -20)
            toast(f"BRIGHTNESS {b}%")
        elif cmd == "screenshot":
            self.shot_pending = True
            self.sound.play("click")
        elif cmd == "tutorial":
            self.tutorial_on = not self.tutorial_on
            self.tutorial_t = now
        elif cmd == "reset":
            self.scene.reset_all(now)
            toast("SCENE RESET")
        elif cmd == "voice_toggle":
            v = self.voice
            if v is None:
                toast("VOICE NOT AVAILABLE", config.AMBER)
            elif v.status in ("LISTENING", "STARTING"):
                v.stop()
                toast("VOICE OFF")
            else:
                v.start()
                toast("VOICE STARTING")
        elif cmd == "fullscreen":
            self.window_requests.append("fullscreen")
        return True

    def _metrics(self, gf):
        fps = self.loop_fps.fps
        m = self.ctx.metrics
        m["app_fps"] = f"{fps:.0f}" if fps > 0 else "--"
        m["camera"] = self.camera_info
        m["camera_fps"] = f"{self.camera_fps:.0f}" if self.camera_fps else "--"
        m["mediapipe"] = f"{self.inference_ms:.0f} ms" if self.inference_ms is not None else "--"
        m["latency"] = f"{self.latency_ms:.0f} ms" if self.latency_ms is not None else "--"
        m["tracking"] = gf.tracking
        m["gesture"] = gf.pose if gf.hand_present else "NO HAND"
        m["state"] = gf.state

    def render(self, frame, gf, now):
        st, s, fx = self.settings, self.s, self.fx
        # fixed draw order (back to front)
        canvas = fx.background.apply(frame)
        glow = fx.new_glow()
        face = self.last_face
        fc = None
        if face is not None:
            fc = ((face.eye_a[0] + face.eye_b[0]) / 2, (face.eye_a[1] + face.eye_b[1]) / 2)
        self.env.draw_back(canvas, glow, now, fc)
        if st["tog_particles"]:
            fx.particles.draw(canvas, glow, now)
        if st["tog_scan"]:
            fx_mod.scanline(canvas, glow, self.workspace, now, period=9.0, s=s)
        self.scene.draw(canvas, glow, now, self.T)
        self.lab.draw(canvas, glow, now, self.T)
        if self.env.on:
            blips = [(o.x, o.y, config.CYAN) for o in self.scene.objects if o.dying is None]
            if gf.center is not None:
                blips.append((gf.center[0], gf.center[1], config.GREEN))
            if self.energy.second.center is not None:
                blips.append((self.energy.second.center[0], self.energy.second.center[1], config.GREEN))
            if self.energy.core_visible:
                blips.append((self.energy.pos[0], self.energy.pos[1], config.VIOLET))
            self.env.draw_radar(canvas, glow, now, self.T, blips)
        fx.bursts.draw(canvas, glow, s)
        self.dock.draw(canvas, glow, self.ctx, self.wm.view, gf.cursor)
        self.wm.draw(canvas, glow, self.ctx)
        self.rings.draw(canvas, glow, now, s)
        if st["tog_trails"]:
            fx.trail.add(gf.cursor if gf.state in ("HOVER", "SELECT") else None, now)
            fx.trail.draw(canvas, glow, now, s)
        if st["tog_skeleton"] and gf.pts is not None:
            fx_mod.draw_hand(canvas, glow, gf.pts, gf.state, s)
        if st["tog_skeleton"] and self.energy.second.pts is not None:
            fx_mod.draw_hand(canvas, glow, self.energy.second.pts, "IDLE", s)
        try:
            self.energy_fx.draw(canvas, glow, self.energy, now, self.T, show_labels=True)
        except Exception as exc:                     # never let an effect crash the app
            print(f"[energy] effect error, energy switched off: {exc!r}")
            st["tog_energy"] = False
            self.hud.toast("ENERGY EFFECTS OFF (ERROR)", now, config.AMBER)
        self.visor.draw(canvas, glow, now, self.T)
        self.holo.draw(canvas, glow, now, self.T)
        self.blast.draw(canvas, glow, now, self.T)
        canvas = self.fire.draw(canvas, glow, now, self.T)
        self.freeze.draw(canvas, glow, now, self.T)
        if self.pc.active:
            draw_pc_link(canvas, glow, self.T, s, self.pc, gf, now)
        if st["tog_tag"] and not self.pc.active:
            self.hud.draw_gesture_tag(canvas, glow, gf, self.grab_kind)
        self.hud.draw_cursor(canvas, glow, gf, now)
        if st["tog_bloom"]:
            canvas = fx_mod.apply_bloom(canvas, glow)
        canvas = self.blast.post(canvas, now)
        canvas = self.env.glitch(canvas, now)
        self.hud.draw_top(canvas, glow, self.ctx, show_debug=not st["tog_clean"])
        if not st["tog_clean"] or self.voice is not None and self.voice.last_heard:
            draw_voice_strip(canvas, self.T, s, self.voice, now, self.hud.top_h)
        if st["tog_hints"] and not self.pc.active:
            self.hud.draw_hints(canvas, energy=self.energy.core_visible if st["tog_energy"] else None)
        x0, _, x1, _ = self.workspace
        self.hud.draw_toasts(canvas, now, (x0 + x1) // 2)
        if self.tutorial_on:
            draw_tutorial(canvas, self.T, s, now, self.tutorial_t,
                          self.voice.status if self.voice is not None else "OFF")
        if self.boot.active(now):
            canvas = self.boot.draw(canvas, now)
        return canvas


# ---------------------------------------------------------------------- live run
def message_screen(title, lines, size=(1280, 720)):
    """A QUANTIX-styled error / info screen (used when the camera or model fails)."""
    w, h = size
    img = np.full((h, w, 3), (12, 6, 3), np.uint8)
    T = TextRenderer(h / 720.0)
    T(img, config.APP_NAME, (w // 2, int(h * 0.3)), 40, config.CYAN, "mm", bold=True, spacing=10)
    T(img, title, (w // 2, int(h * 0.42)), 20, config.AMBER, "mm", bold=True, spacing=2)
    for i, ln in enumerate(lines):
        T(img, ln, (w // 2, int(h * 0.52) + i * 30), 14, config.WHITE, "mm")
    T(img, "Press Q to close", (w // 2, int(h * 0.85)), 12, config.GREY, "mm")
    return img


def show_message_until_quit(title, lines):
    cv2.namedWindow(config.WINDOW_NAME_8, cv2.WINDOW_NORMAL)
    img = message_screen(title, lines)
    while True:
        cv2.imshow(config.WINDOW_NAME_8, img)
        key = cv2.waitKey(50) & 0xFF
        if key in (ord("q"), 27):
            break
        if cv2.getWindowProperty(config.WINDOW_NAME_8, cv2.WND_PROP_VISIBLE) < 1:
            break
    cv2.destroyAllWindows()


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="QUANTIX ULTIMATE - Stage 10 NEXUS")
    p.add_argument("--camera", type=int, default=config.CAMERA_INDEX)
    p.add_argument("--width", type=int, default=config.CAMERA_WIDTH)
    p.add_argument("--height", type=int, default=config.CAMERA_HEIGHT)
    p.add_argument("--fps", type=int, default=config.CAMERA_FPS)
    p.add_argument("--mode", choices=["art", "normal", "clean", "demo"], default=config.START_MODE)
    p.add_argument("--no-boot", action="store_true", help="skip the start-up sequence")
    p.add_argument("--no-sound", action="store_true")
    p.add_argument("--no-mirror", action="store_true")
    p.add_argument("--fullscreen", action="store_true")
    p.add_argument("--video", default=None, help="video file instead of the webcam (testing)")
    p.add_argument("--no-energy", action="store_true", help="start with the energy abilities off")
    p.add_argument("--no-face", action="store_true", help="do not load face tracking (wink visor)")
    p.add_argument("--no-voice", action="store_true", help="do not start voice commands")
    p.add_argument("--hd", action="store_true",
                   help="draw the interface at 1920x1080 (sharper recordings, needs a faster PC)")
    return p.parse_args(argv)


def run(argv=None):
    args = parse_args(argv)
    from tracker import HandAssigner, HandTracker

    print("QUANTIX ULTIMATE - STAGE 10 NEXUS (camera-based virtual interface)")
    try:
        tracker = HandTracker(num_hands=2 if config.ENERGY_TWO_HANDS else config.NUM_HANDS)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}")
        show_message_until_quit("HAND MODEL NOT FOUND", [str(config.MODEL_PATH),
                                "hand_landmarker.task must be in the QUANTIX folder."])
        return 1

    source = args.video if args.video else args.camera
    cam = Camera(source, args.width, args.height, args.fps)
    if not cam.start():
        print(f"ERROR: {cam.error}")
        tracker.close()
        show_message_until_quit("CAMERA UNAVAILABLE", [cam.error or "Unknown camera error",
                                "Try: main.py --camera 1"])
        return 1
    cam_info = f"{cam.width}x{cam.height} {cam.backend}"
    print(f"Camera {source}: {cam_info} (requested {args.width}x{args.height})")
    print(__doc__.split("Keys:")[1].strip() if "Keys:" in __doc__ else "")

    sound = SoundFX(enabled=False if args.no_sound else None)
    app = App(mode=args.mode, boot=not args.no_boot, camera_info=cam_info, sound=sound)
    if args.no_energy:
        app.settings["tog_energy"] = False
    assigner = HandAssigner()
    face_tracker = None
    if config.FACE_ENABLED and not args.no_face:
        try:
            from face import FaceTracker
            face_tracker = FaceTracker()
            app.face_status = "ON (every %d frames)" % config.FACE_EVERY_N_FRAMES
            print("Face tracking ON: wink one eye for the visor scan.")
        except FileNotFoundError:
            app.face_status = "NO MODEL FILE"
            print(f"Face model not found ({config.FACE_MODEL_PATH}); wink visor off. Key V still works.")
        except Exception as exc:                     # noqa: BLE001
            app.face_status = "ERROR"
            print(f"Face tracking could not start: {exc!r}")
    if not face_tracker:
        app.settings["tog_visor"] = False
    if config.VOICE_ENABLED and not args.no_voice:
        from voice import VoiceControl
        app.voice = VoiceControl(enabled=True)
        print(f"Voice: {app.voice.status}  (say: QUANTIX SHIELD / QUANTIX HELP)")
    mirror = config.MIRROR and not args.no_mirror
    win = config.WINDOW_NAME_8
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win, cam.width, cam.height)
    fullscreen = args.fullscreen
    if fullscreen:
        cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    start = time.perf_counter()
    from pipeline import DetectPipeline
    pipe = DetectPipeline(cam, tracker, face_tracker, mirror, start,
                          want_face=lambda: app.settings["tog_visor"])
    last_seq = 0
    last_good = time.perf_counter()
    try:
        while True:
            res = pipe.get(last_seq, timeout=0.05)
            stalled = not cam.running or time.perf_counter() - last_good > 2.0
            if stalled and res is None:
                # camera lost: show a message and try to reconnect every 2 seconds
                img = message_screen("CAMERA SIGNAL LOST", ["Reconnecting...",
                                     "Check the cable or close other camera apps."],
                                     (cam.width or 1280, cam.height or 720))
                cv2.imshow(win, img)
                key = cv2.waitKey(400) & 0xFF
                if key in (ord("q"), 27):
                    break
                cam.stop()
                cam = Camera(source, args.width, args.height, args.fps)
                if cam.start():
                    pipe.set_camera(cam)
                    last_good = time.perf_counter()
                continue
            if res is None:
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                continue
            last_seq, frame, hands, face, arrived, now, infer_ms = res
            last_good = time.perf_counter()
            fh, fw = frame.shape[:2]
            app.inference_ms = infer_ms
            app.camera_fps = cam.fps
            primary, secondary = assigner.split(hands)
            landmarks = primary.landmarks if primary else None
            if args.hd and fh < 1080:
                frame = cv2.resize(frame, (1920, 1080), interpolation=cv2.INTER_LINEAR)
            out = app.process(frame, landmarks, now, captured_at=arrived,
                              second=secondary.landmarks if secondary else None,
                              score=primary.score if primary else 1.0, face=face)
            cv2.imshow(win, out)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            if not handle_key(app, key, now):
                app.window_requests.append("fullscreen")
            for req in app.window_requests:
                fullscreen = apply_window_request(win, req, fullscreen, app, cam)
            app.window_requests.clear()
            if cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        pipe.stop()
        app.pc.stop()                       # never leave the mouse button pressed
        if app.voice is not None:
            app.voice.stop()
        cam.stop()
        tracker.close()
        if face_tracker is not None:
            face_tracker.close()
        cv2.destroyAllWindows()
        print("QUANTIX SHUTDOWN")
    return 0


def apply_window_request(win, req, fullscreen, app, cam):
    """Fullscreen toggle and the small always-on-top window used in PC LINK."""
    try:
        if req == "fullscreen":
            fullscreen = not fullscreen
            cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN,
                                  cv2.WINDOW_FULLSCREEN if fullscreen else cv2.WINDOW_NORMAL)
        elif req == "pc_mini" and config.PC_MINI_WINDOW:
            if fullscreen:
                cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_NORMAL)
                fullscreen = False
            mw, mh = config.PC_MINI_SIZE
            cv2.resizeWindow(win, mw, mh)
            cv2.moveWindow(win, app.pc.sw - mw - 24, app.pc.sh - mh - 90)
            if hasattr(cv2, "WND_PROP_TOPMOST"):
                cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
        elif req == "pc_restore" and config.PC_MINI_WINDOW:
            if hasattr(cv2, "WND_PROP_TOPMOST"):
                cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 0)
            cv2.resizeWindow(win, cam.width or 1280, cam.height or 720)
            cv2.moveWindow(win, 60, 40)
    except cv2.error as exc:
        print(f"[window] {req} not supported here: {exc}")
    return fullscreen


NEW_KEYS = {"j": "env", "y": "physics_cycle", "z": "particles_cycle", "x": "fire", "b": "blast", "g": "hologram", "t": "freeze", "p": "pc_toggle", "n": "voice_toggle",
            "u": "tutorial", "s": "screenshot"}


def handle_key(app, key, now):
    """Keyboard shortcuts. Returns False only for the fullscreen toggle."""
    if key == 255:
        return True
    ch = chr(key).lower() if key < 128 else ""
    if ch == " ":
        app.boot.skip()
    elif ch == "m":
        order = ["art", "normal", "clean", "demo"]
        app.set_mode(order[(order.index(app.settings["mode"]) + 1) % len(order)], now)
    elif ch == "c":
        app.settings["tog_clean"] = not app.settings["tog_clean"]
    elif ch == "h":
        app.settings["tog_hints"] = not app.settings["tog_hints"]
    elif ch == "k":
        app.wm.toggle("keyboard", now)
    elif ch in "123456" and ch:
        wid = DOCK_ENTRIES[int(ch) - 1][0]
        app.wm.toggle(wid, now)
    elif ch == "r":
        app.scene.reset_all(now)
        app.hud.toast("SCENE RESET", now)
    elif ch == "l":
        app.wm.reset_layout()
        app.hud.toast("WINDOW LAYOUT RESET", now)
    elif ch == "v":
        app.trigger_visor(now)
    elif ch == "e":
        app.settings["tog_energy"] = not app.settings["tog_energy"]
        app.hud.toast(f"ENERGY {'ON' if app.settings['tog_energy'] else 'OFF'}", now)
    elif ch == "f":
        return False
    elif ch in NEW_KEYS:
        app.command(NEW_KEYS[ch], now)
    return True


if __name__ == "__main__":
    sys.exit(run())
