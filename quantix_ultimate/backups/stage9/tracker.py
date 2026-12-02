"""
QUANTIX ULTIMATE - Stage 7
tracker.py - MediaPipe hand landmark detection (Tasks API, VIDEO mode).

Uses the existing hand_landmarker.task in the QUANTIX folder (read only).
"""

import time
from dataclasses import dataclass

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

import config


@dataclass
class Hand:
    landmarks: np.ndarray     # (21, 3) normalised x, y, z
    handedness: str           # "Left" / "Right" as MediaPipe reports it
    score: float


class HandTracker:
    def __init__(self, model_path=None, num_hands=None):
        self.model_path = model_path or config.MODEL_PATH
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Hand model not found at {self.model_path}. "
                "It should be QUANTIX\\hand_landmarker.task."
            )

        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(
                model_asset_path=str(self.model_path)
            ),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands or config.NUM_HANDS,
            min_hand_detection_confidence=config.MIN_DETECTION_CONFIDENCE,
            min_hand_presence_confidence=config.MIN_PRESENCE_CONFIDENCE,
            min_tracking_confidence=config.MIN_TRACKING_CONFIDENCE,
        )
        self.detector = vision.HandLandmarker.create_from_options(options)
        self._last_ts = -1
        self.last_inference_ms = 0.0   # measured, shown in the debug HUD

    def detect(self, rgb, timestamp_ms):
        """rgb: HxWx3 uint8 RGB image. Returns a list of Hand."""
        # MediaPipe VIDEO mode needs strictly increasing timestamps.
        timestamp_ms = int(timestamp_ms)
        if timestamp_ms <= self._last_ts:
            timestamp_ms = self._last_ts + 1
        self._last_ts = timestamp_ms

        image = mp.Image(image_format=mp.ImageFormat.SRGB,
                         data=np.ascontiguousarray(rgb))
        t0 = time.perf_counter()
        result = self.detector.detect_for_video(image, timestamp_ms)
        self.last_inference_ms = (time.perf_counter() - t0) * 1000.0

        hands = []
        for i, lms in enumerate(result.hand_landmarks or []):
            arr = np.array([[p.x, p.y, p.z] for p in lms], dtype=np.float64)
            label, score = "Unknown", 0.0
            if result.handedness and i < len(result.handedness):
                cat = result.handedness[i][0]
                label, score = cat.category_name, float(cat.score)
            hands.append(Hand(arr, label, score))
        return hands

    def close(self):
        self.detector.close()


class HandAssigner:
    """Stage 9: keeps the same physical hand as the 'primary' hand from frame to
    frame when two hands are tracked (MediaPipe may list them in any order)."""

    def __init__(self, max_jump=0.25):
        self.prev = None              # last primary wrist (normalised x, y)
        self.max_jump = max_jump

    def split(self, hands):
        """Returns (primary, secondary) Hand objects (or None)."""
        if not hands:
            self.prev = None
            return None, None
        if len(hands) == 1:
            self.prev = hands[0].landmarks[0, :2].copy()
            return hands[0], None
        if self.prev is not None:
            d = [float(np.linalg.norm(h.landmarks[0, :2] - self.prev)) for h in hands]
            i = int(np.argmin(d))
        else:
            # first time: prefer the hand MediaPipe calls "Right", else the larger one
            rights = [k for k, h in enumerate(hands) if h.handedness == "Right"]
            if rights:
                i = rights[0]
            else:
                size = [float(np.linalg.norm(h.landmarks[9, :2] - h.landmarks[0, :2])) for h in hands]
                i = int(np.argmax(size))
        primary = hands[i]
        secondary = hands[1 - i] if len(hands) > 1 else None
        self.prev = primary.landmarks[0, :2].copy()
        return primary, secondary
