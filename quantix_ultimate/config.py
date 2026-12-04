"""
QUANTIX ULTIMATE - Stage 7
config.py - every tunable setting in one place.

Beginner tip: change values here, not inside the other modules.
"""

from pathlib import Path

# ---------------------------------------------------------------- paths
APP_DIR = Path(__file__).resolve().parent          # ...\QUANTIX\quantix_ultimate
PROJECT_DIR = APP_DIR.parent                       # ...\QUANTIX
MODEL_PATH = PROJECT_DIR / "hand_landmarker.task"  # existing model, never modified

APP_NAME = "QUANTIX"
TAGLINE = "BEYOND THE POSSIBLE."
WINDOW_NAME = "QUANTIX ULTIMATE - STAGE 7"

# ---------------------------------------------------------------- camera
CAMERA_INDEX = 0
CAMERA_WIDTH = 1280          # requested; the webcam may give something else
CAMERA_HEIGHT = 720
CAMERA_FPS = 30              # requested; real FPS is measured and shown
CAMERA_USE_MJPG = True       # most USB webcams need MJPG for 720p at 30 fps
MIRROR = True                # selfie view, like Stage 6.2

# ---------------------------------------------------------------- tracking
NUM_HANDS = 1                # the gestures use one hand (beginner friendly)
MIN_DETECTION_CONFIDENCE = 0.6
MIN_PRESENCE_CONFIDENCE = 0.6
MIN_TRACKING_CONFIDENCE = 0.6
HAND_LOST_GRACE = 0.30       # seconds a lost hand keeps its state (no motion)

# One Euro filter (landmark smoothing). Works in pixels.
#   min_cutoff lower = smoother when still, beta higher = less lag when moving.
FILTER_MIN_CUTOFF = 1.2
FILTER_BETA = 0.015
FILTER_D_CUTOFF = 1.0

# ---------------------------------------------------------------- gestures
# All distances are measured in "palm sizes" (wrist to middle knuckle),
# so the gestures behave the same near or far from the camera.
PINCH_ON = 0.33              # thumb-index gap below this -> pinch starts
PINCH_OFF = 0.48             # gap above this -> pinch ends (hysteresis)
PINCH_MIN_REACH = 0.75       # index tip must be away from the palm (not a fist)

FINGER_EXTENDED_BELOW = 50   # total joint bend (deg) below this = extended
FINGER_CURLED_ABOVE = 90     # total joint bend (deg) above this = curled

POSE_ENTER_FRAMES = 3        # frames a new pose must hold before it counts
POSE_EXIT_FRAMES = 4         # frames needed to leave a grab/rotate/zoom

DWELL_TIME = 0.9             # seconds of pointing to select
KEY_DWELL_TIME = 0.55        # keyboard / calculator keys select faster
CLICK_MEMORY = 0.45          # pinch-click uses the key pointed at within this time
DWELL_RADIUS_GRACE = 0.08    # seconds the finger may slip off a target

ROTATE_GAIN = 0.010          # radians per pixel of fist movement
ROTATE_DEADZONE = 1.5        # pixels per frame ignored (removes tremor)
ROTATE_INERTIA = 2.5         # higher = spin stops sooner after release
ZOOM_GAIN = 0.8              # scale change per palm size of vertical travel
ZOOM_DEADZONE = 0.008        # palm sizes per frame ignored

SWIPE_WINDOW = 0.40          # seconds
SWIPE_DISTANCE = 1.5         # palm sizes of horizontal travel
SWIPE_COOLDOWN = 0.9         # seconds between swipes

# ---------------------------------------------------------------- scene
MAX_OBJECTS = 8
MOVE_SMOOTHING = 14.0        # higher = objects follow the hand faster
SCALE_SMOOTHING = 10.0
SCALE_MIN = 0.5
SCALE_MAX = 2.2
OBJECT_BASE_SIZE = 62        # pixels at 720p
GRAB_RADIUS = 1.9            # x object size, how close a pinch must be

# ---------------------------------------------------------------- look
# OpenCV colours are B, G, R
CYAN = (255, 230, 40)
CYAN_SOFT = (200, 160, 30)
VIOLET = (255, 70, 175)
VIOLET_SOFT = (170, 40, 120)
WHITE = (245, 245, 245)
GREY = (150, 150, 160)
GREEN = (140, 255, 120)
AMBER = (60, 190, 255)
PANEL_TINT = (40, 22, 14)

BACKGROUND_DIM = 0.55        # 1.0 = raw camera, lower = darker, more cinematic
BLOOM_STRENGTH = 0.75
PARTICLE_COUNT = 110
TRAIL_SECONDS = 0.45

# Fonts tried in order (Windows first). Falls back to OpenCV fonts.
FONT_CANDIDATES = [
    "C:/Windows/Fonts/bahnschrift.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
FONT_BOLD_CANDIDATES = [
    "C:/Windows/Fonts/seguisb.ttf",
    "C:/Windows/Fonts/bahnschrift.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

# ---------------------------------------------------------------- start-up toggles
START_CLEAN_FEED = False     # True hides FPS / tracking / gesture debug text
START_HINTS = True
START_PARTICLES = True
START_TRAILS = True
START_SKELETON = True
START_BLOOM = True

# ====================================================================== Stage 8
ELECTRIC_BLUE = (255, 140, 30)
WINDOW_NAME_8 = "QUANTIX - VIRTUAL COMPUTER (STAGE 8)"
SUBTITLE = "CAMERA-BASED VIRTUAL INTERFACE"

# start-up mode: "normal" (everything), "clean" (no debug text), "demo" (polished)
START_MODE = "normal"
BOOT_SEQUENCE = True          # animated start-up; press SPACE to skip
BOOT_SECONDS = 3.6

# windows that are open when the app starts
START_WINDOWS = ["objects"]
WINDOW_FLOAT = 1.5            # pixels of gentle floating motion (0 = off)

# virtual keyboard (sizes in pixels at 720p, scaled with the window height)
KEYBOARD_KEY_SIZE = 50
KEYBOARD_KEY_GAP = 6
KEYBOARD_POSITION = "bottom-center"   # or (x, y) in 720p pixels, e.g. (360, 300)
KEY_FLASH_SECONDS = 0.25
TEXT_MAX_CHARS = 2000

# drawing canvas
BRUSH_SIZES = {"S": 3, "M": 7, "L": 14}
DRAW_UNDO_STEPS = 12

# sound (uses the sounddevice package already in .venv; turns itself off if
# no audio device is available)
SOUND_ENABLED = True
SOUND_VOLUME = 0.18

# dwell speed presets (SYSTEM window) and smoothing presets
DWELL_PRESETS = {"FAST": 0.6, "NORMAL": 0.9, "SLOW": 1.3}
SMOOTHING_PRESETS = {"LOW": (2.0, 0.03), "MEDIUM": (1.2, 0.015), "HIGH": (0.6, 0.008)}

START_SCANLINES = True
START_GESTURE_TAG = True
NOTES_DIR = APP_DIR / "notes"

# ====================================================================== Stage 9: Iron Protocol (energy)
ENERGY_ENABLED = True          # SYSTEM > ENERGY or key E toggles it
ENERGY_TWO_HANDS = True        # track 2 hands (needed for the shield)
THUMB_MAX_BEND = 55            # degrees: thumb counts as extended below this bend
THUMB_MIN_REACH = 1.0          # thumb tip distance from the pinky knuckle, in palm sizes

SUMMON_HOLD = 0.35             # seconds of steady open palm before the core appears
SUMMON_MAX_SPEED = 3.0         # palm sizes / s: a moving (swiping) hand does not summon
SUMMON_SECONDS = 0.9           # materialise animation
REARM_SECONDS = 0.15           # palm must close / leave this long before a new summon
CORE_HOVER_OFFSET = 1.6        # core floats this many palm sizes above the palm centre (just past the fingertips)
CORE_RADIUS = 0.42             # core radius in palm sizes
CORE_SPRING = 140.0            # follow stiffness (higher = tighter follow)
CORE_LOST_SECONDS = 1.2        # hand missing this long -> core dissipates
CORE_DISMISS_FIST = 1.0        # hold a fist this long to dismiss the core

THROW_ARM_SECONDS = 0.6        # core must hover this long before it can be thrown
THROW_WINDOW = 0.28            # seconds of motion analysed for a throw
THROW_MIN_SPEED = 9.0          # palm sizes / s peak speed
THROW_MIN_DIST = 2.2           # palm sizes travelled in the window
THROW_CONSISTENCY = 0.8        # direction consistency (cosine)
PUSH_MIN_GROWTH = 0.30         # forward push: palm grows 30 % within the window
THROW_COOLDOWN = 0.8           # seconds after a throw before a new summon

CHARGE_SECONDS = 2.5           # pinch time from 0 % to 100 %
PULSE_MIN_CHARGE = 0.25        # charge needed for a pulse
PULSE_FLICK_SPEED = 6.0        # palm sizes / s right after releasing the pinch
PULSE_FLICK_WINDOW = 0.45      # seconds after release to flick
ORBIT_MIN_SWEEP = 300          # degrees of circular hand motion to spin the rings
SHIELD_HOLD = 0.3              # both palms open this long -> shield
SHIELD_RELEASE = 0.25          # either palm closed this long -> shield off

# ====================================================================== Stage 9.1: wink -> visor scan
FACE_MODEL_PATH = PROJECT_DIR / "face_landmarker.task"   # official MediaPipe face model
FACE_ENABLED = True            # used only if the model file exists
FACE_EVERY_N_FRAMES = 2        # analyse the face every 2nd frame (saves speed)
WINK_CLOSED = 0.55             # eye-blink score at or above = eye closed
WINK_OPEN = 0.30               # the other eye's score must stay at or below this
WINK_HOLD = 0.15               # seconds the wink must last (ignores glitches)
WINK_COOLDOWN = 2.8            # seconds before another wink can trigger

# ---------------------------------------------------------------- Stage 10 NEXUS
WINDOW_NAME_10 = "QUANTIX - NEXUS (STAGE 10)"
DETECT_WIDTH = 640             # hand/face models get a smaller copy of the frame (faster, same accuracy)
# voice (built-in Windows speech, offline)
VOICE_ENABLED = True
VOICE_REQUIRE_WAKE = True      # say "QUANTIX ..." (or "computer ...") before a command
VOICE_MIN_CONFIDENCE = 0.55
# PC LINK (hand -> real mouse)
PC_ACTIVE_BOX = (0.18, 0.14, 0.82, 0.70)   # part of the camera image mapped to the whole screen
PC_CLICK_LOOKBACK = 0.12       # pinch clicks where the finger was this long before the pinch
PC_EXIT_FIST = 1.5             # hold a fist this long to leave PC LINK
PC_MOUSE_OVERRIDE_PX = 40      # real mouse moved this far -> pause hand control
PC_PAUSE_SECONDS = 1.5
PC_MINI_WINDOW = True          # QUANTIX shrinks to a small always-on-top window in PC LINK
PC_MINI_SIZE = (640, 360)
# powers
BLAST_FIST_MIN = 0.2           # fist held at least this long ...
BLAST_FIST_MAX = 1.5           # ... and at most this long (longer = dismiss / rotate)
BLAST_OPEN_WINDOW = 0.45       # then the hand must be fully open within this time
BLAST_PUSH_GROWTH = 1.12       # ... while pushing towards the camera (palm looks 12 % bigger)
BLAST_COOLDOWN = 0.8
FREEZE_SECONDS = 4.0
VOICE_SHIELD_SECONDS = 3.0     # "QUANTIX SHIELD" without raising two hands
CAPTURES_DIR = APP_DIR / "captures"
# Stage 10.1: dragon fire (two open palms pushed towards the camera)
FIRE_PUSH_WINDOW = 0.45        # seconds analysed for the push
FIRE_PUSH_GROWTH = 1.15        # both palms must look 15 % bigger (moving towards the camera)
FIRE_SECONDS = 3.0             # one push = one 3-second burst (close the hands before the next one)
FIRE_COOLDOWN = 1.0
# Stage 10.2: smoother PC LINK + more gestures
PC_FILTER_MIN_CUTOFF = 0.8     # cursor steadiness when the hand is still (lower = steadier)
PC_FILTER_BETA = 0.012         # how fast it follows quick moves (higher = less lag)
PC_GLIDE = 22.0                # 125 Hz cursor glide speed towards the hand
PC_DRAG_START_PX = 45          # pinch + move this far (screen px) = drag instead of click
PC_RIGHT_PINCH = 0.35          # thumb-to-middle-tip gap (palm sizes) for a right click
PC_SCROLL_DEADZONE = 0.25      # V-sign: palm sizes from the start before scrolling begins
PC_SCROLL_SPEED = 900          # wheel units per second at 1 palm size from the start (120 = 1 notch)
PC_VOLUME_STEP = 0.22          # thumb+pinky: palm sizes of travel per volume step
PC_FLICK_DIST = 1.0            # 3 fingers: palm sizes of quick travel for Task View / desktop

# ---------------------------------------------------------------- Stage 11 LAB
ENV_ENABLED = True             # sci-fi room: floor grid, light shafts, holo rings, radar (key J)
PHYS_GRAVITY = 1400            # px/s^2 at 720p (key Y: OFF -> GRAVITY -> ZERO-G)
PHYS_RESTITUTION = 0.62        # bounciness 0..1
PHYS_AIR_DRAG = 0.25
PHYS_ZEROG_DRAG = 0.08
PHYS_FLOOR_FRICTION = 0.97
PHYS_THROW_GAIN = 1.15         # thrown objects keep this much of your hand speed
PHYS_IMPACT_SPEED = 260        # px/s: harder hits throw sparks

# ====================================================================== Stage 12 ART
# THEME = "glass": the calm, minimal look (frosted glass, thin white lines, one soft
# accent, almost nothing on screen until you use it).  THEME = "classic": the old neon look.
THEME = "glass"
if THEME == "glass":
    CYAN = (250, 228, 196)        # ice blue accent (B, G, R)
    CYAN_SOFT = (150, 138, 122)
    VIOLET = (248, 214, 236)      # soft lavender for active / grabbed
    VIOLET_SOFT = (140, 120, 135)
    ELECTRIC_BLUE = (225, 180, 135)
    WHITE = (246, 246, 246)
    GREY = (165, 165, 170)
    GREEN = (200, 236, 200)
    AMBER = (160, 205, 245)
    PANEL_TINT = (26, 23, 21)
    UI_INK = (40, 36, 34)
    UI_INK_HOVER = (64, 58, 54)
    UI_EDGE = (120, 116, 112)
    BACKGROUND_DIM = 0.80
    BLOOM_STRENGTH = 0.40
    START_HINTS = False
    START_PARTICLES = False
    START_TRAILS = False
    START_SCANLINES = False
    START_GESTURE_TAG = False
    START_WINDOWS = []
    START_MODE = "art"
    SCENE_START_EMPTY = True      # 3D objects appear when you use the Objects app (or press R)
    ENV_ENABLED = False           # the sci-fi room is still there: key J
    WINDOW_FLOAT = 0.8
    BOOT_SECONDS = 2.6
    DOCK_IDLE_ALPHA = 0.28        # the dock fades back when your hand is not near it
    FONT_CANDIDATES = ["C:/Windows/Fonts/segoeuil.ttf", "C:/Windows/Fonts/segoeui.ttf"] + FONT_CANDIDATES
    FONT_BOLD_CANDIDATES = ["C:/Windows/Fonts/seguisb.ttf"] + FONT_BOLD_CANDIDATES
else:
    SCENE_START_EMPTY = False
    DOCK_IDLE_ALPHA = 1.0

# ---------------------------------------------------------------- Stage 13 VOICE PC
VOICE_AWAKE_SECONDS = 60       # "QUANTIX LISTEN": commands without the wake word for this long
VOICE_MOUSE_STEP = 120         # pixels per "mouse up / down / left / right"
# Stage 13.1: push-to-talk
VOICE_PTT_KEY = 0xA3           # Right Ctrl: hold it while you speak (no wake word needed)
# any of these keys works as the talk key (many new laptops have no Right Ctrl, only a Copilot key)
VOICE_PTT_KEYS = {0xA3: "RIGHT CTRL", 0xA5: "RIGHT ALT", 0x78: "F9"}
VOICE_PTT_GRACE = 2.0          # seconds after letting go that the result still counts
VOICE_PTT_MIN_CONFIDENCE = 0.45   # a little more forgiving while you hold the key
VOICE_PTT_ONLY = True          # voice_pc.py: ignore speech when the key is not held
