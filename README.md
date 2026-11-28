# QUANTIX — BEYOND THE POSSIBLE.

A camera-based, hand-controlled holographic computer interface built with
Python, OpenCV and MediaPipe. Point, pinch and gesture at your webcam to
operate floating glass windows, type on a virtual keyboard, draw, calculate,
manipulate 3D objects and summon a cinematic energy core.

> QUANTIX is a 2D interface drawn over the live webcam image. It is not a
> physical hologram, and the "energy" abilities are visual effects only.

## Features

- **Hand tracking** with the MediaPipe Tasks API (up to two hands), One Euro
  smoothing, hand-size-relative thresholds and a gesture state machine with
  debounce and hysteresis.
- **Virtual computer**: dock, floating glass windows (drag, focus, open/close
  animations), virtual QWERTY keyboard, notes editor with save, drawing canvas,
  calculator, 3D object manager and a live system panel (FPS, latency, tracking).
- **Iron Protocol energy abilities**: summon an energy core with an open palm,
  move it, spin its rings, charge it with a pinch, release a pulse, throw it,
  or raise both palms for an energy shield.
- **Wink visor scan**: wink one eye and a holographic visor scans the screen
  and tags every tracked object (needs the face model, see below).
- **Cinematic presentation**: boot sequence, bloom, particles, scan lines,
  normal / clean / demo modes, optional synthesized sound.

## Requirements

- Windows 10/11 (other systems may work; tested on Windows)
- Python 3.13
- A webcam

## Installation

```powershell
git clone https://github.com/AvishekDangal804/Quantix01.git
cd Quantix01
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The MediaPipe models live in the repository root:

- `hand_landmarker.task` (required)
- `face_landmarker.task` (optional, enables the wink visor)

If a model is missing, download it from Google's MediaPipe model storage:

```powershell
Invoke-WebRequest -Uri "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task" -OutFile "hand_landmarker.task"
Invoke-WebRequest -Uri "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task" -OutFile "face_landmarker.task"
```

## Run

```powershell
cd quantix_ultimate
..\.venv\Scripts\python.exe self_test.py      # tests that need no webcam
..\.venv\Scripts\python.exe main.py           # start QUANTIX
```

Useful options: `--mode demo` (polished recording layout), `--mode clean`,
`--no-boot`, `--no-sound`, `--no-energy`, `--no-face`, `--camera 1`,
`--width 1280 --height 720`, `--fullscreen`.

Keys: `Q`/`Esc` quit · `Space` skip boot · `M` mode · `C` clean UI · `H` hints ·
`K` keyboard · `1`–`6` windows · `R` reset objects · `L` reset layout ·
`F` fullscreen · `E` energy on/off · `V` visor scan.

## Gestures

| Gesture | Action |
| --- | --- |
| Point (index finger) | Cursor; hold still on a button, key or object to select it |
| Point, then pinch | Click what you were pointing at (fast typing) |
| Pinch a title bar / canvas / 3D object | Drag the window / draw / grab the object |
| Fist | Rotate the selected 3D object |
| V-sign up / down | Zoom the selected 3D object |
| Open hand, fast sideways | Switch the focused window |
| Open palm (5 fingers), held still | Summon the energy core above your fingertips |
| Pinch in empty space (core out) | Charge the core; release keeps the charge |
| Release pinch + flick | Energy pulse |
| Fast throw / push toward the camera | Launch the core |
| Circle the hand | Spin the core's rings |
| Fist held 1 s | Dismiss the core |
| Both palms open | Energy shield between the hands |
| Wink one eye | Visor scan |

All thresholds are in `quantix_ultimate/config.py`.

## Project structure

```
hand_tracking.py              Stage 6.2 original prototype (kept as is)
stage5_backup.py              Stage 5 prototype
hand_landmarker.task          MediaPipe hand model
face_landmarker.task          MediaPipe face model (optional)
quantix_ultimate/
  main.py                     app loop, event routing, modes
  config.py                   all settings
  camera.py, tracker.py       threaded webcam capture, MediaPipe hand tracking
  gestures.py                 smoothing, finger geometry, gesture state machine
  scene.py                    3D wireframe objects
  ui_kit.py, windows.py       design system and window manager
  dock.py, hud.py, boot.py    launcher, HUD, start-up sequence
  apps/                       objects, keyboard, notes, draw, calculator, system
  energy.py, fx_energy.py     energy core, shield, pulse: logic and visuals
  face.py, visor.py           wink detection and visor scan
  fx.py, sound.py             effects and synthesized sound
  self_test.py                tests without a webcam
  main_stage7.py              previous Stage 7 app
  backups/                    exact copies of Stage 7 and Stage 8
```

## Credits

- Hand and face tracking: [MediaPipe](https://developers.google.com/mediapipe)
  by Google. The `.task` model files are Google's, distributed under the
  Apache License 2.0.
- Built with OpenCV, NumPy and Pillow.

**QUANTIX — BEYOND THE POSSIBLE.**
