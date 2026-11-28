# QUANTIX ULTIMATE - Stage 7

One integrated hand-controlled holographic interface, built from Stage 6.2.
Stage 6.2 and its backups in the QUANTIX folder are untouched.

## Run it (PowerShell)

```powershell
cd C:\Users\Avishek\QUANTIX\quantix_ultimate

# 1. checks that need no webcam (imports, model, gesture logic, drawing)
..\.venv\Scripts\python.exe self_test.py

# 2. start the app
..\.venv\Scripts\python.exe main.py
```

Useful options:

```powershell
..\.venv\Scripts\python.exe main.py --clean              # clean feed for recording
..\.venv\Scripts\python.exe main.py --fullscreen
..\.venv\Scripts\python.exe main.py --camera 1           # second webcam
..\.venv\Scripts\python.exe main.py --width 1920 --height 1080
..\.venv\Scripts\python.exe main.py --width 960 --height 540   # if FPS is low
```

Keys: `Q`/`Esc` quit, `C` clean feed, `H` hints, `1` `2` `3` panels, `R` reset scene, `F` fullscreen.

## Gestures

| Gesture | What it does |
| --- | --- |
| Open hand | Idle. Nothing moves. |
| Point (index finger only) | Cursor. Hold still on a button, tab or object for 0.9 s to select. |
| Pinch (thumb + index) on an object | Grab it and move it. Release to drop. |
| Fist | Rotate the selected object. Let go and it keeps spinning briefly. |
| V-sign (index + middle) | Zoom the selected object: move up = bigger, down = smaller. |
| Open hand, fast sideways move | Swipe to the next / previous panel. |

## Panels

- **OBJECTS**: cube, sphere, pyramid, QUANTIX core cards (select, or spawn if none), reset position.
- **TOOLS**: spawn each object type, delete selected, reset all.
- **SYSTEM**: clean feed, hints, particles, trails, skeleton, glow.

## Files

| File | Job |
| --- | --- |
| `main.py` | App loop, connects everything, keyboard |
| `config.py` | All settings (camera, thresholds, colours, fonts) |
| `camera.py` | Threaded webcam capture, measured FPS |
| `tracker.py` | MediaPipe HandLandmarker (uses `..\hand_landmarker.task`) |
| `gestures.py` | One Euro smoothing, finger geometry, gesture state machine |
| `scene.py` | 3D wireframe objects and their manipulation |
| `ui.py` | Glass panels, buttons, cursor, HUD, hints, toasts |
| `fx.py` | Background, particles, bursts, trails, hand skeleton, glow |
| `self_test.py` | Tests that run without a webcam |

## Tuning (config.py)

- Shaky objects: lower `FILTER_MIN_CUTOFF` (smoother) or `MOVE_SMOOTHING`.
- Laggy hand: raise `FILTER_BETA`.
- Pinch too hard / too easy: `PINCH_ON` / `PINCH_OFF`.
- Selecting too slow / too fast: `DWELL_TIME`.
- Rotation or zoom too fast: `ROTATE_GAIN`, `ZOOM_GAIN`.
- Low FPS: smaller camera size, `PARTICLE_COUNT`, or turn GLOW off in SYSTEM.
