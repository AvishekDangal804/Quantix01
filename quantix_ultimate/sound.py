"""
QUANTIX ULTIMATE - Stage 8
sound.py - optional short interface sounds, synthesised with numpy.

Uses the 'sounddevice' package that is already in the .venv.  If it is
missing or no audio output works, sound switches itself off and the app
carries on silently.  Nothing is downloaded and no audio files are needed.
"""

import time

import numpy as np

import config

RATE = 44100


def _tone(freqs, dur, vol, decay=18.0, sweep=None):
    t = np.linspace(0, dur, int(RATE * dur), endpoint=False)
    out = np.zeros_like(t)
    for f in freqs:
        if sweep:
            f = f + (sweep - f) * t / dur
            phase = 2 * np.pi * np.cumsum(f) / RATE
            out += np.sin(phase)
        else:
            out += np.sin(2 * np.pi * f * t)
    out /= max(len(freqs), 1)
    env = np.exp(-decay * t) * np.minimum(1.0, t / 0.004)
    return (out * env * vol).astype(np.float32)


def _roar(dur, vol, seed=5):
    """Stage 10.1: fire roar - low rumbling noise with a fast attack."""
    rng = np.random.default_rng(seed)
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    x = rng.standard_normal(n)
    y = np.zeros(n)
    a = 0.0
    k = 0.06                                   # simple low-pass: rumble
    for i in range(0, n, 64):                  # block-wise so it stays fast
        blk = x[i:i + 64]
        ys = np.empty_like(blk)
        for j, v in enumerate(blk):
            a += k * (v - a)
            ys[j] = a
        y[i:i + 64] = ys
    crackle = (rng.random(n) > 0.997) * rng.standard_normal(n) * 0.8
    env = np.minimum(1.0, t / 0.03) * np.exp(-1.6 * t)
    out = (y / (np.abs(y).max() + 1e-9) + crackle) * env
    return (out / (np.abs(out).max() + 1e-9) * vol).astype(np.float32)


class SoundFX:
    def __init__(self, enabled=None):
        self.available = False
        self.enabled = config.SOUND_ENABLED if enabled is None else enabled
        self._sd = None
        self._last = {}
        v = config.SOUND_VOLUME
        self.clips = {
            "key": _tone([1400], 0.05, v * 0.7, decay=60),
            "click": _tone([880, 1320], 0.08, v, decay=40),
            "open": _tone([440], 0.18, v, decay=12, sweep=990),
            "close": _tone([880], 0.16, v, decay=14, sweep=330),
            "grab": _tone([300, 600], 0.09, v, decay=30),
            "spawn": _tone([520, 780, 1040], 0.25, v, decay=10),
            "deny": _tone([220], 0.12, v, decay=20),
            "swipe": _tone([600], 0.14, v * 0.8, decay=16, sweep=1500),
            "boot": _tone([110, 220, 330], 1.2, v * 0.8, decay=2.5),
            "fire": _roar(1.4, v * 1.6),
            "blast": _tone([90, 180], 0.5, v * 1.2, decay=6, sweep=40),
        }
        try:
            import sounddevice as sd       # already installed in the project .venv
            sd.query_devices(kind="output")
            self._sd = sd
            self.available = True
        except Exception:                  # noqa: BLE001  (no package / no device)
            self.available = False
        if not self.available:
            self.enabled = False

    def play(self, name):
        if not (self.enabled and self.available) or name not in self.clips:
            return
        now = time.perf_counter()
        if now - self._last.get(name, 0) < 0.04:    # avoid machine-gun repeats
            return
        self._last[name] = now
        try:
            self._sd.play(self.clips[name], RATE, blocking=False)
        except Exception:                  # noqa: BLE001
            self.available = False         # device went away: go silent, keep running
            self.enabled = False
