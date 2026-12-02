"""OBJECTS window: select, spawn, delete and reset the 3D objects.
Moving, rotating and zooming happen directly in the workspace with gestures."""

import ui_kit as K
import scene as scene_mod
from ui_kit import Widget
from windows import App

KINDS = ["cube", "sphere", "pyramid", "core"]


class ObjectsApp(App):
    wid = "objects"
    title = "OBJECTS"
    icon = "objects"
    size = (300, 292)

    def layout(self):
        s = self.s
        cw = self.content_size[0]
        g = int(8 * s)
        card_w, card_h = (cw - g) // 2, int(62 * s)
        self.widgets = []
        for i, kind in enumerate(KINDS):
            r, c = divmod(i, 2)
            self.widgets.append(Widget(f"card_{kind}", (c * (card_w + g), r * (card_h + g),
                                                        card_w, card_h), "", "card"))
        y = 2 * (card_h + g) + int(4 * s)
        bw = (cw - 2 * g) // 3
        bh = int(40 * s)
        for i, (wid, label) in enumerate([("new", "+ NEW"), ("delete", "DELETE"),
                                           ("reset", "RESET")]):
            self.widgets.append(Widget(wid, (i * (bw + g), y, bw, bh), label))
        y += bh + g
        self.widgets.append(Widget("reset_all", (0, y, cw, int(34 * s)), "RESET ALL OBJECTS",
                                   font=12))
        self.readout_y = y + int(34 * s) + int(12 * s)

    def is_on(self, widget_id, ctx):
        sel = ctx.scene.selected
        return widget_id.startswith("card_") and sel is not None and sel.kind == widget_id[5:]

    def on_activate(self, widget_id, ctx):
        sc, now = ctx.scene, ctx.now
        if widget_id.startswith("card_"):
            obj, spawned = sc.select_kind(widget_id[5:], now)
            if obj is None:
                ctx.toast("OBJECT LIMIT REACHED", K.AMBER)
            else:
                ctx.toast(f"{scene_mod.LABELS[obj.kind]} {'SPAWNED' if spawned else 'SELECTED'}")
                ctx.fx.burst(obj.x, obj.y)
        elif widget_id == "new":
            kind = sc.selected.kind if sc.selected else "core"
            obj = sc.spawn(kind, now)
            if obj is None:
                ctx.toast("OBJECT LIMIT REACHED", K.AMBER)
            else:
                ctx.toast(f"{scene_mod.LABELS[kind]} SPAWNED")
                ctx.fx.burst(obj.x, obj.y, n=40)
        elif widget_id == "delete":
            o = sc.selected
            if o is None:
                ctx.toast("NOTHING SELECTED", K.AMBER)
            else:
                ctx.fx.burst(o.x, o.y, color=K.VIOLET, n=45)
                sc.delete(o.id, now)
                ctx.toast(f"{scene_mod.LABELS[o.kind]} DELETED", K.VIOLET)
        elif widget_id == "reset":
            if sc.selected and sc.reset(sc.selected.id):
                ctx.toast("POSITION RESET")
        elif widget_id == "reset_all":
            sc.reset_all(now)
            ctx.toast("OBJECTS RESET")

    def draw(self, frame, glow, ox, oy, ctx, view):
        s, T = self.s, ctx.T
        self.draw_widgets(frame, glow, ox, oy, ctx, view)
        counts = {}
        for o in ctx.scene.objects:
            if o.dying is None:
                counts[o.kind] = counts.get(o.kind, 0) + 1
        for w in self.widgets[:4]:
            kind = w.id[5:]
            x, y, ww, hh = w.rect
            on = self.is_on(w.id, ctx)
            col = K.VIOLET if on else K.CYAN
            K_icon_mini(frame, kind, (ox + x + int(30 * s), oy + y + hh // 2), 17 * s, col, ctx.now)
            T(frame, scene_mod.LABELS[kind].replace("QUANTIX ", ""),
              (ox + x + int(58 * s), oy + y + hh // 2 - int(8 * s)), 13, K.WHITE, "lm", bold=True)
            n = counts.get(kind, 0)
            sub = "SELECTED" if on else (f"{n} in scene" if n else "select to spawn")
            T(frame, sub, (ox + x + int(58 * s), oy + y + hh // 2 + int(10 * s)), 10,
              K.VIOLET if on else K.GREY, "lm")
        sel = ctx.scene.selected
        rows = [("SELECTED", scene_mod.LABELS[sel.kind] if sel else "NONE"),
                ("SCALE", f"{sel.tscale:.2f}x" if sel else "-"),
                ("OBJECTS", f"{sum(counts.values())} / {ctx.max_objects}")]
        for i, (k, v) in enumerate(rows):
            yy = oy + self.readout_y + i * int(17 * s)
            T(frame, k, (ox, yy), 10, K.GREY, "lm")
            T(frame, v, (ox + self.content_size[0], yy), 12,
              K.VIOLET if i == 0 and sel else K.WHITE, "rm", bold=i == 0)


def K_icon_mini(frame, kind, center, size, color, now):
    """Small rotating wireframe of an object kind."""
    import cv2
    import numpy as np
    verts, edges = (scene_mod.CORE_OUTER if kind == "core" else scene_mod.GEOMETRY[kind])
    R = scene_mod._rot_x(-0.4) @ scene_mod._rot_y(now * 0.8)
    v = verts @ R.T
    pts = (np.stack([v[:, 0], v[:, 1]], 1) * size + np.array(center)).astype(np.int32)
    for a, b in edges:
        cv2.line(frame, tuple(pts[a]), tuple(pts[b]), color, 1, cv2.LINE_AA)
