"""
QUANTIX ULTIMATE - Stage 9 "Iron Protocol"
energy.py - logic for the holographic energy abilities (no drawing here).

    OPEN PALM (5 fingers, held still)  summon the energy core above the palm
    MOVE HAND                          the core follows (spring-smoothed)
    TILT / ROLL HAND                   rotates the core's rings
    CIRCLE THE HAND                    rings spin up (core orbit), core stays steady
    PINCH (in empty space)             charge 0-100 %, release keeps the charge
    RELEASE PINCH + FLICK              energy pulse (needs >= 25 % charge)
    FAST THROW / FORWARD PUSH          launch the core; it flies off and fades
    FIST HELD 1 s                      dismiss the core
    BOTH PALMS OPEN                    energy shield between the hands

Everything is a visual simulation drawn over the webcam image.
All thresholds live in config.py (Stage 9 section).
"""

import math
from collections import deque

import numpy as np

import config
from gestures import FINGERS, FingerStates, OneEuroFilter, finger_bend, palm_center, palm_size, thumb_extended

# core states
DORMANT, SUMMONING, HOVER, LAUNCHED, VANISH, DISSIPATE = (
    "DORMANT", "SUMMONING", "HOVER", "LAUNCHED", "VANISH", "DISSIPATE")
VANISH_SECONDS = 0.45
DISSIPATE_SECONDS = 0.6


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class SecondHand:
    """Lightweight tracking of the second hand (used only for the shield)."""

    def __init__(self):
        self.filter = OneEuroFilter()
        self.fingers = FingerStates()
        self.last_seen = -10.0
        self.pts = None
        self.center = None
        self.palm = 0.0
        self.five_open = False

    def update(self, norm, w, h, now):
        if norm is None:
            self.five_open = False              # the shield's own release timer smooths dropouts
            if now - self.last_seen > 0.3:
                self.filter.reset()
                self.pts = None
                self.five_open = False
            return
        if now - self.last_seen > 0.3:
            self.filter.reset()
        self.last_seen = now
        px = np.asarray(norm, dtype=np.float64).copy()
        px[:, 0] *= w
        px[:, 1] *= h
        px[:, 2] *= w
        pts = self.filter(px, now)
        self.pts = pts
        self.palm = palm_size(pts)
        c = palm_center(pts)
        self.center = np.array([c[0], c[1]])
        st = self.fingers.update({f: finger_bend(pts, f) for f in FINGERS})
        self.five_open = all(v == "ext" for v in st.values()) and thumb_extended(pts, self.palm)


class EnergySystem:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = h / 720.0
        self.state = DORMANT
        self.t_state = 0.0
        self.pos = np.array([w / 2, h / 2], float)
        self.vel = np.zeros(2)
        self.palm = 120.0 * self.s
        self.charge = 0.0
        self.ring_angle = np.array([0.0, 1.2, 2.4])
        self.ring_speed = np.array([1.1, -0.8, 0.6])
        self.ring_boost = 0.0
        self.ring_tilt = 0.0
        self.prev_roll = None
        self.armed = True
        self.open_since = None
        self.closed_since = 0.0
        self.cooldown_until = 0.0
        self.hover_since = 0.0
        self.last_hand = -10.0
        self.fist_since = None
        self.hist = deque()                 # (t, x, y, palm)
        self.launch = None                  # dict(kind, dir)
        self.trail = deque(maxlen=26)
        self.scale = 0.0
        # pinch charge / pulse
        self.pinching = False
        self.charging = False
        self.release_t = None
        self.free_charge = 0.0              # charge gathered without a core
        self.free_pos = None
        # effects for the renderer
        self.shockwaves = []                # (x, y, t0, power)
        self.pulses = []                    # (x, y, t0, power)
        self.orbit_until = 0.0
        self.last_orbit = -10.0
        # shield
        self.second = SecondHand()
        self.shield_on = False
        self.both_since = None
        self.notboth_since = None
        self.shield_center = None
        self.shield_r = 0.0
        self.shield_t0 = 0.0
        self.shield_hold_until = 0.0        # Stage 10: voice shield stays up without two palms
        self.shield_block = False           # Stage 10: hologram uses two hands, no shield then
        self.stats = {"summons": 0, "throws": 0, "pulses": 0, "shields": 0}

    # ------------------------------------------------------------------ helpers
    @property
    def core_active(self):
        return self.state in (SUMMONING, HOVER)

    @property
    def core_visible(self):
        return self.state != DORMANT

    def _set(self, state, now):
        self.state, self.t_state = state, now

    def _speed(self, now, span=0.09):
        """Recent palm speed in palm sizes per second."""
        pts = [p for p in self.hist if now - p[0] <= span]
        if len(pts) < 2:
            return 0.0
        (t0, x0, y0, _), (t1, x1, y1, _) = pts[0], pts[-1]
        dt = max(t1 - t0, 1e-3)
        return math.hypot(x1 - x0, y1 - y0) / dt / max(self.palm, 1.0)

    def _throw_check(self, now):
        pts = [p for p in self.hist if now - p[0] <= config.THROW_WINDOW]
        if len(pts) < 4:
            return None
        arr = np.array(pts)
        disp = arr[-1, 1:3] - arr[0, 1:3]
        palm = max(np.median(arr[:, 3]), 1.0)
        dist = np.linalg.norm(disp) / palm
        seg = np.diff(arr[:, 1:3], axis=0)
        dts = np.maximum(np.diff(arr[:, 0]), 1e-3)
        speeds = np.linalg.norm(seg, axis=1) / dts / palm
        peak = speeds.max()
        growth = arr[-1, 3] / max(arr[0, 3], 1.0) - 1.0
        if dist >= config.THROW_MIN_DIST and peak >= config.THROW_MIN_SPEED:
            d = disp / max(np.linalg.norm(disp), 1e-6)
            norms = np.linalg.norm(seg, axis=1)
            ok = norms > 1e-6
            cons = float(np.sum((seg[ok] @ d)) / max(np.sum(norms[ok]), 1e-6))
            if cons >= config.THROW_CONSISTENCY:
                return {"kind": "lateral", "dir": d, "speed": peak * palm}
        if growth >= config.PUSH_MIN_GROWTH and dist < 1.5:
            return {"kind": "push", "dir": np.array([0.0, -0.15]), "speed": 0.0}
        return None

    def _orbit_sweep(self, now):
        pts = [p for p in self.hist if now - p[0] <= 1.2]
        if len(pts) < 12:
            return 0.0, 0.0
        arr = np.array(pts)[:, 1:3]
        c = arr.mean(axis=0)
        v = arr - c
        r = np.linalg.norm(v, axis=1).mean() / max(self.palm, 1.0)
        ang = np.arctan2(v[:, 1], v[:, 0])
        sweep = float(np.sum([_wrap(b - a) for a, b in zip(ang[:-1], ang[1:])]))
        return math.degrees(sweep), r

    # ------------------------------------------------------------------ main update
    def update(self, gf, second_landmarks, now, frame_events=(), enabled=True, score=1.0):
        """gf: GestureFrame of the primary hand. Returns a list of event names."""
        ev = []
        dt = 1 / 30 if not hasattr(self, "_last") else min(max(now - self._last, 1e-3), 0.1)
        self._last = now
        hand = bool(gf is not None and gf.hand_present and gf.pts is not None and gf.tracking == "LOCKED")
        confident = score >= 0.6
        if hand:
            self.last_hand = now
            self.palm += (gf.palm - self.palm) * 0.25
            self.hist.append((now, gf.center[0], gf.center[1], gf.palm))
        while self.hist and now - self.hist[0][0] > 1.3:
            self.hist.popleft()
        five = hand and confident and gf.five_open

        # ---------------- arming: the palm must close (or leave) before a new summon
        if five:
            if self.open_since is None:
                self.open_since = now
            self.closed_since = None
        else:
            self.open_since = None
            if self.closed_since is None:
                self.closed_since = now
            if now - self.closed_since >= config.REARM_SECONDS:
                self.armed = True

        target = None
        if hand:
            target = np.array([gf.center[0], gf.center[1] - config.CORE_HOVER_OFFSET * self.palm])

        # ---------------- shield (two open palms)
        self._update_shield(gf, second_landmarks, five, now, ev)

        if not enabled:
            if self.core_visible and self.state not in (VANISH, DISSIPATE):
                self._set(DISSIPATE, now)
            self._advance_effects(now, dt, ev)
            return ev

        # ---------------- summon
        if (self.state == DORMANT and five and self.armed and now >= self.cooldown_until
                and not self.shield_on and self.open_since is not None
                and now - self.open_since >= config.SUMMON_HOLD
                and self._speed(now) < config.SUMMON_MAX_SPEED):
            self._set(SUMMONING, now)
            self.pos = target + np.array([0.0, -1.4 * self.palm])
            self.vel[:] = 0
            self.armed = False
            self.charge = 0.0
            self.trail.clear()
            self.prev_roll = None
            self.stats["summons"] += 1
            ev.append("summon")

        # ---------------- hovering core
        if self.core_active:
            if self.state == SUMMONING and now - self.t_state >= config.SUMMON_SECONDS:
                self._set(HOVER, now)
                self.hover_since = now
            k = config.CORE_SPRING
            if hand:
                tgt = target
                if now < self.orbit_until:                # keep the core steady while circling
                    pts = np.array([[p[1], p[2]] for p in self.hist if now - p[0] <= 0.8])
                    tgt = pts.mean(axis=0) - np.array([0, config.CORE_HOVER_OFFSET * self.palm])
                # critically damped spring, integrated in small sub-steps so it stays
                # stable even when the camera runs slowly (large dt)
                n = max(1, int(math.ceil(dt / (1 / 240))))
                h = dt / n
                for _ in range(n):
                    acc = k * (tgt - self.pos) - 2.0 * math.sqrt(k) * self.vel
                    self.vel += acc * h
                    self.pos += self.vel * h
                if not np.all(np.isfinite(self.pos)):       # never let a bad value through
                    self.pos = np.array(tgt, float)
                    self.vel[:] = 0
                # hand roll rotates the rings
                roll = math.atan2(gf.pts[9][0] - gf.pts[0][0], -(gf.pts[9][1] - gf.pts[0][1]))
                if self.prev_roll is not None:
                    self.ring_tilt += _wrap(roll - self.prev_roll) * 1.4
                self.prev_roll = roll
            else:
                self.vel *= 0.85
                self.prev_roll = None
                if now - self.last_hand > config.CORE_LOST_SECONDS:
                    self._set(DISSIPATE, now)
                    ev.append("dissipate")
            # dismiss with a held fist
            if hand and gf.pose == "FIST":
                self.fist_since = self.fist_since or now
                if now - self.fist_since >= config.CORE_DISMISS_FIST:
                    self._set(DISSIPATE, now)
                    self.fist_since = None
                    ev.append("dissipate")
            else:
                self.fist_since = None
            # circular hand motion spins the rings
            if self.state == HOVER and now - self.last_orbit > 1.0:
                sweep, radius = self._orbit_sweep(now)
                if abs(sweep) >= config.ORBIT_MIN_SWEEP and radius > 0.3:
                    self.ring_boost = math.copysign(7.0, sweep)
                    self.orbit_until = now + 0.9
                    self.last_orbit = now
                    ev.append("orbit")

        # ---------------- pinch: charge, release, flick = pulse
        self._update_charge(gf, hand, frame_events, now, dt, ev)

        # ---------------- throw / push
        if (self.state == HOVER and hand and now - self.hover_since >= config.THROW_ARM_SECONDS
                and gf.pose in ("OPEN", "RELAXED") and not self.pinching
                and not (self.release_t is not None and now - self.release_t <= config.PULSE_FLICK_WINDOW)):
            t = self._throw_check(now)
            if t is not None:
                self.launch = t
                v = t["dir"] * max(t["speed"] * 1.6, 1900 * self.s)
                self.vel = v if t["kind"] == "lateral" else np.array([0.0, -90.0 * self.s])
                self._set(LAUNCHED, now)
                self.shockwaves.append((self.pos[0], self.pos[1], now, 0.6 + self.charge))
                self.stats["throws"] += 1
                ev.append("throw")

        self._advance_effects(now, dt, ev)
        return ev

    def _update_charge(self, gf, hand, frame_events, now, dt, ev):
        pinch = hand and gf.pose == "PINCH"
        if pinch and not self.pinching:
            used = any(e[0] in ("click", "grab_start") for e in frame_events) or gf.grab_target is not None
            self.charging = not used and not self.shield_on
            self.pinching = True
        if pinch and self.charging:
            if self.core_active:
                before = self.charge
                self.charge = min(1.0, self.charge + dt / config.CHARGE_SECONDS)
                if before < 1.0 <= self.charge:
                    ev.append("charge_full")
            else:
                self.free_charge = min(1.0, self.free_charge + dt / config.CHARGE_SECONDS)
                self.free_pos = gf.cursor
        if not pinch and self.pinching:
            self.pinching = False
            if self.charging:
                self.release_t = now
            self.charging = False
        if self.release_t is not None:
            if now - self.release_t > config.PULSE_FLICK_WINDOW:
                self.release_t = None
                if not self.core_active:
                    self.free_charge = 0.0          # charge without a core fades away
            elif hand:
                power = self.charge if self.core_active else self.free_charge
                if power >= config.PULSE_MIN_CHARGE and self._speed(now) >= config.PULSE_FLICK_SPEED:
                    src = self.pos if self.core_active else np.array(self.free_pos or gf.center)
                    self.pulses.append((float(src[0]), float(src[1]), now, power))
                    if self.core_active:
                        self.charge = 0.0
                    else:
                        self.free_charge = 0.0
                    self.release_t = None
                    self.stats["pulses"] += 1
                    ev.append("pulse")

    def _update_shield(self, gf, second_landmarks, five, now, ev):
        self.second.update(second_landmarks, self.w, self.h, now)
        both = (five and self.second.five_open and self.second.pts is not None
                and not self.shield_block)
        if both:
            self.both_since = self.both_since or now
            self.notboth_since = None
        else:
            self.both_since = None
            self.notboth_since = self.notboth_since or now
        if not self.shield_on and both and now - self.both_since >= config.SHIELD_HOLD:
            self.shield_on, self.shield_t0 = True, now
            self.armed = False                  # lowering one hand must not summon a core
            self.stats["shields"] += 1
            ev.append("shield_on")
        if (self.shield_on and not both and now >= self.shield_hold_until
                and now - max(self.notboth_since, self.shield_hold_until) >= config.SHIELD_RELEASE):
            self.shield_on = False
            ev.append("shield_off")
        if both:
            c1 = np.array(gf.center)
            c2 = self.second.center
            mid = (c1 + c2) / 2
            r = np.linalg.norm(c1 - c2) / 2 + 0.55 * self.palm
            if self.shield_center is None:
                self.shield_center, self.shield_r = mid, r
            else:
                self.shield_center = self.shield_center + (mid - self.shield_center) * 0.35
                self.shield_r += (r - self.shield_r) * 0.35

    def _advance_effects(self, now, dt, ev):
        self.ring_angle += (self.ring_speed * (1.0 + 0.8 * self.charge) + self.ring_boost) * dt
        self.ring_boost *= math.exp(-1.5 * dt)
        # scale: summon grows, launch push shrinks
        if self.state == SUMMONING:
            k = min(1.0, (now - self.t_state) / config.SUMMON_SECONDS)
            self.scale = 1 + 2.70158 * (k - 1) ** 3 + 1.70158 * (k - 1) ** 2   # ease-out-back
        elif self.state == HOVER:
            self.scale += (1.0 - self.scale) * 0.2
        elif self.state == LAUNCHED:
            self.trail.append((float(self.pos[0]), float(self.pos[1]), now))
            if self.launch["kind"] == "lateral":
                self.vel *= 1.0 + 1.2 * dt
                self.pos += self.vel * dt
                m = 0.25 * self.w
                off = (self.pos[0] < -m or self.pos[0] > self.w + m or
                       self.pos[1] < -m or self.pos[1] > self.h + m)
                if off or now - self.t_state > 1.6:
                    self._set(VANISH, now)
            else:
                k = (now - self.t_state) / 0.8           # flies away into the screen
                self.scale = max(0.0, 1.0 - k) ** 1.5
                self.pos += self.vel * dt
                if k >= 1.0:
                    self._set(VANISH, now)
                    self.shockwaves.append((self.pos[0], self.pos[1], now, 0.5))
        elif self.state == VANISH:
            if now - self.t_state >= VANISH_SECONDS:
                self._set(DORMANT, now)
                self.cooldown_until = now + config.THROW_COOLDOWN
                self.armed = False
                self.charge = 0.0
                ev.append("reset")
        elif self.state == DISSIPATE:
            self.scale *= math.exp(-5 * dt)
            if now - self.t_state >= DISSIPATE_SECONDS:
                self._set(DORMANT, now)
                self.cooldown_until = now + 0.4
                self.armed = False
                self.charge = 0.0
                ev.append("reset")
        self.shockwaves = [x for x in self.shockwaves if now - x[2] < 0.7]
        self.pulses = [x for x in self.pulses if now - x[2] < 1.0]

    # ------------------------------------------------------------------ Stage 10 (voice)
    def force_summon(self, now, pos=None):
        """Summon the core without the open-palm gesture. True if it appeared."""
        if self.state != DORMANT or self.shield_on:
            return False
        p = np.array(pos if pos is not None else (self.w * 0.5, self.h * 0.45), float)
        self._set(SUMMONING, now)
        self.pos = p
        self.vel[:] = 0
        self.armed = False
        self.charge = 0.0
        self.trail.clear()
        self.prev_roll = None
        self.last_hand = now                # give the hand time to appear
        self.stats["summons"] += 1
        return True

    def dismiss(self, now):
        if self.core_visible and self.state not in (VANISH, DISSIPATE):
            self._set(DISSIPATE, now)
            return True
        return False

    def force_shield(self, now, center, radius, seconds):
        """Raise the shield for a few seconds (voice command)."""
        was = self.shield_on
        self.shield_on = True
        if not was:
            self.shield_t0 = now
            self.stats["shields"] += 1
        self.shield_center = np.array(center, float)
        self.shield_r = float(radius)
        self.shield_hold_until = now + seconds
        self.notboth_since = now
        self.armed = False
        return not was

    def drop_shield(self, now):
        self.shield_hold_until = 0.0
        if self.shield_on:
            self.shield_on = False
            return True
        return False

    # ------------------------------------------------------------------ readouts
    def readout(self):
        return {
            "state": self.state,
            "charge": int(round(self.charge * 100)),
            "ring": float(np.mean(np.abs(self.ring_speed)) * (1 + 0.8 * self.charge) + abs(self.ring_boost)),
            "shield": self.shield_on,
        }
