# QUANTIX ULTIMATE - Stage 12: ART (calm minimal-glass look)

## Stage 12 ART - what's new

The default look is now **minimal glass**: soft ice-blue / lavender palette, frosted
panels with thin neutral edges, light typography (Segoe UI Light), a quiet wordmark
and clock instead of the top bar, no hint bar, a thin line-art hand, a ring cursor,
a dock that fades back when your hand is away, and an empty space at start (press
`R` or open Objects for the 3D objects). Every power is still there - it only
appears when you use it.

- Key `M` cycles ART -> NORMAL -> CLEAN -> DEMO; say "QUANTIX ART MODE".
- Want the old neon look? In `config.py` set `THEME = "classic"`.

---

# Stage 11: LAB (sci-fi room, physics, particle simulations)

## Stage 11 LAB - what's new

| Feature | How |
|---|---|
| Sci-fi environment (on by default) | Holographic floor grid sliding towards you, light shafts, holo rings around you (follow your face), radar with your hands / objects as blips, live bar graphs, glitch when switched. Key `J` / "QUANTIX ENVIRONMENT". |
| Physics | Key `Y` / "QUANTIX GRAVITY" / "QUANTIX ZERO GRAVITY" / "QUANTIX PHYSICS OFF". Objects fall, bounce off the walls and each other and spin. PINCH an object, swing, open the hand = throw. Blast, dragon flame, energy pulses and throws push them. |
| Particle lab | Key `Z` cycles SWARM -> GALAXY -> SMOKE -> OFF, or say "QUANTIX SWARM / GALAXY / SMOKE / PARTICLES OFF". Swarm: 1 400 particles orbit your fingertip (pinch = pull in, open palm = burst). Galaxy: 3 200-star spiral, sweep your hand to spin it, pinch to move it. Smoke: real-time fluid you stir with your finger. |

---

# Stage 10: NEXUS (voice, PC LINK, new powers)

## Stage 10 NEXUS - what's new

| Feature | How |
|---|---|
| Voice commands (offline, built into Windows) | Say "QUANTIX" + command: SHIELD, HOLOGRAM, FREEZE TIME, BLAST, OPEN DRAW / NOTES / KEYBOARD / CALCULATOR, CLOSE ALL, SUMMON CORE, VISOR SCAN, MOUSE ON / OFF, VOLUME UP / DOWN, MUTE, PLAY, BRIGHTNESS UP / DOWN, SCREENSHOT, DEMO MODE, HELP. Key `N` turns voice on/off. |
| PC LINK - your hand is the real mouse | Key `P`, F8 (works from any window) or "QUANTIX MOUSE ON". Point = move cursor, pinch = click / drag, V-sign up/down = scroll, fast swipe = Alt+Tab. Leave: fist 1.5 s, F8 or "QUANTIX MOUSE OFF". QUANTIX shrinks to a small always-on-top window. Touching the real mouse pauses hand control. |
| Repulsor blast | Make a fist, then punch the hand open towards the camera. Key `B` / "QUANTIX BLAST". Knocks the 3D objects back. |
| Hologram | Key `G` / "QUANTIX HOLOGRAM". Raise both hands: spread = bigger, tilt = rotate, move = drag. |
| Time freeze | Key `T` / "QUANTIX FREEZE TIME". The camera image freezes for 4 s, only your hand skeleton moves. |
| Gesture guide | Key `U` / "QUANTIX HELP". |
| Screenshot | Key `S` / "QUANTIX SCREENSHOT" -> `quantix_ultimate\captures\`. |
| Dragon flame (10.1) | Show BOTH open palms, then push them towards the camera: fire pours out of your hands while you keep them open; close the hands to stop. Key `X` / "QUANTIX DRAGON FIRE". |
| Faster (10.1) | The hand / face AI now runs in a background thread while the picture is drawn, and the drawing itself is ~35 % cheaper. |
| Faster tracking | The hand / face models get a 640 px copy of each frame (`DETECT_WIDTH` in config.py). |
| Sharper recordings | `main.py --hd` draws the interface at 1920x1080 (needs a faster PC). |

Voice uses Windows' own speech recogniser (System.Speech): no install, no internet.
If it shows VOICE OFF (NO RECOGNIZER), add English speech in Windows Settings >
Time & language > Speech. Stage 9 is copied in `backups\stage9\`. Self test: 48 checks.

---

# Stage 9: Iron Protocol (Virtual Computer + Energy Core)

A camera-based virtual computer interface controlled with one hand: floating
glass windows, a virtual keyboard, notes, drawing, a calculator, 3D objects and
a system panel. It is a 2D interface drawn over your webcam image, not a
physical hologram.

Stage 6.2 files in the QUANTIX folder are untouched. Stage 7 is kept in two ways:
`main_stage7.py` (runnable) and `backups\stage7\`. Stage 8 is copied in `backups\stage8\`.

## Run it (PowerShell)

```powershell
cd C:\Users\Avishek\QUANTIX\quantix_ultimate
..\.venv\Scripts\python.exe self_test.py      # checks without a webcam (37 tests)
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
`F` fullscreen, `E` energy on/off, `V` visor scan.

## Iron Protocol: energy abilities (Stage 9)

On by default. Toggle with `E`, SYSTEM > ENERGY CORE, or start with `--no-energy`.

| Gesture | Effect |
| --- | --- |
| Open palm, all 5 fingers, held still ~0.35 s | Summon the energy core; it materialises and settles just above your fingertips |
| Move the open hand | The core follows (spring-smoothed) |
| Roll / tilt the hand | Rotates the core's rings |
| Circle the hand once | Rings spin up (core orbit); the core holds steady |
| Pinch in empty space | Charge 0-100 % (2.5 s); releasing keeps the charge |
| Release the pinch, then flick the hand within 0.45 s | Energy pulse (needs >= 25 % charge) |
| Fast throw (open hand, ~0.3 s, quick and straight) | Launch: trail, shockwave, flies off-screen and fades |
| Fast push toward the camera | Launch into the screen |
| Hold a fist 1 s | Dismiss the core |
| Both palms open | Energy shield between the hands; resize by moving hands apart/together |

After a launch or dismiss, close or lower the hand once before summoning again
(no repeated summons while the palm stays open). While the core is out, a fast
open-hand move throws it instead of switching windows. A pinch on a window,
key or 3D object still clicks/grabs it and never charges the core.

All energy effects are a visual simulation drawn over the webcam image.
Thresholds are in the Stage 9 section of `config.py`.

## Wink -> Visor scan (Stage 9.1)

Wink one eye (hold it ~0.15 s, the other eye open): a holographic visor locks
onto your eye, scan lines sweep the screen and every tracked thing is tagged
(hands, 3D objects, windows, the energy core). Normal blinks are ignored.
Key `V` triggers the same scan without a wink.

Needs the official MediaPipe face model in the QUANTIX folder (one-time download,
about 3.7 MB). In PowerShell:

```powershell
Invoke-WebRequest -Uri "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task" -OutFile "C:\Users\Avishek\QUANTIX\face_landmarker.task"
```

Without the file the app runs normally and the wink visor stays off. The face is
analysed every 2nd frame (`FACE_EVERY_N_FRAMES`); start with `--no-face` to skip it.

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
| `energy.py` | Stage 9 energy logic: summon, follow, throw, charge, pulse, orbit, shield |
| `fx_energy.py` | Stage 9 energy visuals: core, rings, arcs, field, trails, shockwaves, shield |
| `face.py` / `visor.py` | Stage 9.1 face tracking + wink detection / visor scan effect |
| `self_test.py` | Tests without a webcam |

## Tuning (config.py)

- Typing speed: `KEY_DWELL_TIME`; general selection: `DWELL_TIME` (or SYSTEM > DWELL).
- Keyboard size / place: `KEYBOARD_KEY_SIZE`, `KEYBOARD_KEY_GAP`, `KEYBOARD_POSITION`.
- Jitter vs lag: SYSTEM > SMOOTHING, or `FILTER_MIN_CUTOFF` / `FILTER_BETA`.
- Pinch sensitivity: `PINCH_ON` / `PINCH_OFF`.
- Low FPS: smaller camera size, SYSTEM > GLOW / PARTICLES off, close unused windows.
