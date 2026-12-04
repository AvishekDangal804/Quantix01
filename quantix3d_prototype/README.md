# QUANTIX 3D PROTOTYPE (Panda3D)

A separate, experimental GPU renderer for QUANTIX. It does **not** change the
working app in `..\quantix_ultimate` - it only imports its camera, MediaPipe,
gesture and energy code (read-only).

## What it shows
- Animated plasma energy sphere (GLSL: domain-warped 3D noise, lightning filaments,
  fresnel rim, white-hot core that brightens with charge)
- Glass shell with reflections and an etched lattice
- Three rings: brushed titanium, mirror chrome, frosted glass - physically based
  (GGX) lighting from the core's own light + key and rim lights + reflections
- GPU-instanced particles (5,000 High / 2,500 Medium): orbiting dust + sparks
- Shock rings on throws and pulses
- HDR render target, two-level bloom, highlight roll-off, vignette, film grain,
  subtle chromatic aberration
- Real-time control from your webcam through the existing QUANTIX logic:
  open palm = summon, the core follows the palm, pinch = charge, fast move = throw,
  fist 1 s = dismiss

## Install (once)
Double-click `INSTALL_PANDA3D.bat` (adds one package, `panda3d`, to `..\.venv`).

## Run
- `START_PROTOTYPE.bat` - webcam
- `START_PROTOTYPE_DEMO.bat` - simulated hand, no webcam needed
- `RUN_SELFTEST.bat` - checks without a webcam, saves frames to `test_frames\`

Keys: `Esc`/`Q` quit, `H` stats, `L` hand dots, `B` bloom, `D` demo hand,
`1`/`2` quality High/Medium, `F` fullscreen, `S` screenshot (`captures\`).

## Measurements (Phase 4)
The frame rate is capped at 60 FPS by default (`--fps 0` = uncapped): an uncapped
loop takes CPU time away from MediaPipe. The stats show which GPU is drawing.

Every second a row is added to `metrics_v2.csv`: render FPS, frame time (avg/max),
tracking FPS, MediaPipe time, GPU load % and VRAM (from `nvidia-smi`), core state,
window size. Run it for a few minutes, then send `metrics_v2.csv` and a screenshot.
