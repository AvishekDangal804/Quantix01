"""SYSTEM window: live camera / tracking / performance readouts and settings.
Every number shown here is measured while the app runs; '--' means not measured yet."""

import config
import ui_kit as K
from ui_kit import Widget
from windows import App

TOGGLES = [("tog_clean", "CLEAN UI"), ("tog_hints", "HINTS"),
           ("tog_particles", "PARTICLES"), ("tog_trails", "TRAILS"),
           ("tog_skeleton", "SKELETON"), ("tog_bloom", "GLOW"),
           ("tog_scan", "SCANLINES"), ("tog_sound", "SOUND"),
           ("tog_energy", "ENERGY CORE"), ("tog_tag", "GESTURE TAG"),
           ("tog_visor", "WINK VISOR")]
MODES = ["art", "normal", "clean", "demo"]


class SystemApp(App):
    wid = "system"
    title = "SYSTEM"
    icon = "system"
    size = (380, 386)

    def layout(self):
        s = self.s
        cw, ch = self.content_size
        g = int(6 * s)
        self.metrics_h = int(84 * s)
        y = self.metrics_h + g
        th = int(28 * s)
        tw = (cw - g) // 2
        self.widgets = []
        for i, (tid, label) in enumerate(TOGGLES):
            r, c = divmod(i, 2)
            self.widgets.append(Widget(tid, (c * (tw + g), y + r * (th + g), tw, th), label,
                                       "toggle", font=11))
        y += 6 * (th + g) + g
        bw = (cw - 2 * g) // 3
        bh = int(38 * s)
        for i, (wid, label) in enumerate([("mode", "MODE"), ("dwell", "DWELL"),
                                           ("smooth", "SMOOTHING")]):
            self.widgets.append(Widget(wid, (i * (bw + g), y, bw, bh), label, font=11))
        y += bh + g
        for i, (wid, label) in enumerate([("reset_scene", "RESET SCENE"),
                                           ("reset_layout", "RESET LAYOUT"),
                                           ("boot", "REPLAY BOOT")]):
            self.widgets.append(Widget(wid, (i * (bw + g), y, bw, int(32 * s)), label, font=10))

    def is_on(self, widget_id, ctx):
        return bool(ctx.settings.get(widget_id, False))

    def sub_text(self, widget_id, ctx):
        if widget_id == "mode":
            return ctx.settings["mode"].upper()
        if widget_id == "dwell":
            return ctx.settings["dwell"]
        if widget_id == "smooth":
            return ctx.settings["smoothing"]
        return None

    def on_activate(self, widget_id, ctx):
        st = ctx.settings
        if widget_id.startswith("tog_"):
            if widget_id == "tog_sound" and not ctx.sound.available:
                ctx.toast("NO AUDIO DEVICE", K.AMBER)
                return
            if widget_id == "tog_visor" and not ctx.face_available:
                ctx.toast("FACE MODEL NOT LOADED - KEY V STILL WORKS", K.AMBER)
                return
            st[widget_id] = not st[widget_id]
            if widget_id == "tog_sound":
                ctx.sound.enabled = st[widget_id]
            label = dict(TOGGLES)[widget_id]
            ctx.toast(f"{label} {'ON' if st[widget_id] else 'OFF'}")
        elif widget_id == "mode":
            ctx.set_mode(MODES[(MODES.index(st["mode"]) + 1) % len(MODES)])
        elif widget_id == "dwell":
            names = list(config.DWELL_PRESETS)
            st["dwell"] = names[(names.index(st["dwell"]) + 1) % len(names)]
            config.DWELL_TIME = config.DWELL_PRESETS[st["dwell"]]
            ctx.toast(f"DWELL {st['dwell']} ({config.DWELL_TIME:.1f} s)")
        elif widget_id == "smooth":
            names = list(config.SMOOTHING_PRESETS)
            st["smoothing"] = names[(names.index(st["smoothing"]) + 1) % len(names)]
            ctx.apply_smoothing(st["smoothing"])
            ctx.toast(f"SMOOTHING {st['smoothing']}")
        elif widget_id == "reset_scene":
            ctx.scene.reset_all(ctx.now)
            ctx.toast("SCENE RESET")
        elif widget_id == "reset_layout":
            ctx.wm.reset_layout()
            ctx.toast("WINDOW LAYOUT RESET")
        elif widget_id == "boot":
            ctx.replay_boot()

    def draw(self, frame, glow, ox, oy, ctx, view):
        s, T = self.s, ctx.T
        m = ctx.metrics
        cw = self.content_size[0]
        items = [("CAMERA", m.get("camera", "--")), ("CAMERA FPS", m.get("camera_fps", "--")),
                 ("APP FPS", m.get("app_fps", "--")), ("MEDIAPIPE", m.get("mediapipe", "--")),
                 ("LATENCY", m.get("latency", "--")), ("TRACKING", m.get("tracking", "--")),
                 ("GESTURE", m.get("gesture", "--")), ("STATE", m.get("state", "--"))]
        colw = (cw - int(10 * s)) // 2
        rect = (ox, oy, cw, self.metrics_h)
        K.rounded_rect(frame, rect, int(8 * s), (18, 11, 6), -1)
        K.rounded_rect(frame, rect, int(8 * s), K.EDGE, 1)
        for i, (k, v) in enumerate(items):
            r, c = divmod(i, 2)
            x = ox + int(10 * s) + c * colw
            y = oy + int(14 * s) + r * int(19 * s)
            T(frame, k, (x, y), 9, K.GREY, "lm")
            col = K.GREEN if v == "LOCKED" else (K.AMBER if v in ("SEARCHING", "HOLD") else K.WHITE)
            T(frame, str(v), (x + colw - int(14 * s), y), 11, col, "rm", bold=True)
        self.draw_widgets(frame, glow, ox, oy, ctx, view)
