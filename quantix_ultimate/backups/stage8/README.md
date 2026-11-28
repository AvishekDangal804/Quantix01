# QUANTIX ULTIMATE - Stage 8: Virtual Computer

A camera-based virtual computer interface controlled with one hand: floating
glass windows, a virtual keyboard, notes, drawing, a calculator, 3D objects and
a system panel. It is a 2D interface drawn over your webcam image, not a
physical hologram.

Stage 6.2 files in the QUANTIX folder are untouched. Stage 7 is kept in two ways:
`main_stage7.py` (runnable) and `backups\stage7\` (exact copies of every file).

## Run it (PowerShell)

```powershell
cd C:\Users\Avishek\QUANTIX\quantix_ultimate
..\.venv\Scripts\python.exe self_test.py      # checks without a webcam (22 tests)
..\.venv\Scripts\python.exe main.py           # Stage 8
```

Options:

```powershell
..\.venv\Scripts\python.exe main.py --mode demo          # polished recording layout
..\.venv\Scripts\python.exe main.py --mode clean         # no debug numbers
..\.venv\Scripts\python.exe main.py --no-boot --no-sound
..\.venv\Scripts\python.exe main.py --width 960 --height 540   # if FPS is low
..\.venv\Scripts\python.exe main.py --camera 1 --fullscreen
..\.venv\Scripts\python.exe main_stage7.py               # previous Stage 7 app
```

Keys: `Q`/`Esc` quit, `Space` skip boot, `M` cycle mode, `C` clean UI, `H` hints,
`K` keyboard, `1`-`6` open/close windows, `R` reset objects, `L` reset window layout,
`F` fullscreen.

## Gestures (one hand)

| Gesture | Action |
| --- | --- |
| Open hand | Idle - nothing moves. Fast sideways move = switch focused window. |
| Point (index only) | Cursor. Hold still on a button, key or object to select it. |
| Point, then pinch | Click the button/key you were pointing at (faster typing). |
| Pinch on a title bar | Drag the window. |
| Pinch in the DRAW canvas | Draw. |
| Pinch on a 3D object | Grab and move it. |
| Fist | Rotate the selected object. |
| V-sign up / down | Zoom the selected object. |

A key never repeats while you hold your finger on it. Move off the key (or
pinch again) to type the same letter twice.

## Windows (dock on the left)

| Window | What works |
| --- | --- |
| OBJECTS | Select / spawn cube, sphere, pyramid, QUANTIX core; + NEW, DELETE, RESET, RESET ALL |
| KEYBOARD | QWERTY, digits, `,` `.`, CAPS, SPACE, DEL, ENTER, CLEAR, HIDE; text field with caret |
| NOTES | Word-wrapped view of the typed text, line/word/char count, KEYBOARD show/hide, CLEAR, SAVE .TXT (to `quantix_ultimate\notes\`) |
| DRAW | Pinch to draw, 6 colours, S/M/L brush, UNDO, CLEAR |
| CALCULATOR | + - x / %, decimals, +/-, DEL, C; safe evaluation, divide-by-zero shows ERROR |
| SYSTEM | Live camera size, camera FPS, app FPS, MediaPipe time, latency, tracking, gesture, state; toggles; MODE / DWELL / SMOOTHING presets; RESET SCENE / LAYOUT; REPLAY BOOT |

Latency = time from the frame arriving from the camera to the finished
interface frame (does not include the webcam's own delay or the display).

## Files

| File | Job |
| --- | --- |
| `main.py` | Stage 8 app loop, event routing, modes, keyboard shortcuts, camera-failure screens |
| `config.py` | All settings (camera, gestures, keyboard size/position, sound, presets) |
| `camera.py` | Threaded capture, FPS, frame timestamps |
| `tracker.py` | MediaPipe HandLandmarker |
| `gestures.py` | One Euro smoothing, finger geometry, state machine, dwell, pinch-click, swipe |
| `scene.py` | 3D wireframe objects |
| `ui.py` | Stage 7 panel UI (used by `main_stage7.py`; text rendering shared) |
| `ui_kit.py` | Stage 8 design system: glass, shadows, widgets, icons |
| `windows.py` | Window manager: focus, z-order, drag, open/close animation |
| `dock.py` / `hud.py` / `boot.py` | Launcher / top bar, hints, gesture tag, cursor / start-up sequence |
| `fx.py` | Background, particles, trails, bloom, energy rings, scan lines, border lights |
| `sound.py` | Optional synthesised sounds via the existing `sounddevice` package |
| `apps\` | One file per window app |
| `self_test.py` | Tests without a webcam |

## Tuning (config.py)

- Typing speed: `KEY_DWELL_TIME`; general selection: `DWELL_TIME` (or SYSTEM > DWELL).
- Keyboard size / place: `KEYBOARD_KEY_SIZE`, `KEYBOARD_KEY_GAP`, `KEYBOARD_POSITION`.
- Jitter vs lag: SYSTEM > SMOOTHING, or `FILTER_MIN_CUTOFF` / `FILTER_BETA`.
- Pinch sensitivity: `PINCH_ON` / `PINCH_OFF`.
- Low FPS: smaller camera size, SYSTEM > GLOW / PARTICLES off, close unused windows.
