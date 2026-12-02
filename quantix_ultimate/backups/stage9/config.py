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
