"""
QUANTIX ULTIMATE - Stage 9.1
face.py - optional face tracking for the WINK -> VISOR SCAN effect.

Uses MediaPipe FaceLandmarker (Tasks API) with blendshapes. It needs the
official model file  QUANTIX\\face_landmarker.task  (download link in
README.md). If the file is missing, face tracking simply stays off.

To save speed the face is only analysed every FACE_EVERY_N_FRAMES frames.
"""

import time
from dataclasses import dataclass

import numpy as np

import config

# landmark indices (478-point face mesh with irises)
EYE_A = (33, 133, 468)     # one eye: outer corner, inner corner, iris centre
EYE_B = (362, 263, 473)    # the other eye


@dataclass
class FaceInfo:
    blink_a: float            # 0 open .. 1 closed, for the eye at EYE_A
    blink_b: float
    eye_a: tuple              # (x, y) pixels in the (mirrored) frame
    eye_b: tuple
    eye_size: float           # pixels between the eye corners (scale)


class FaceTracker:
    def __init__(self, model_path=None):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
        self._mp = mp
        self.model_path = model_path or config.FACE_MODEL_PATH
        if not self.model_path.exists():
            raise FileNotFoundError(str(self.model_path))
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(self.model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.detector = vision.FaceLandmarker.create_from_options(options)
        self._last_ts = -1
        self._frame = 0
        self.last = None
        self.last_ms = 0.0

    def detect(self, rgb, timestamp_ms):
        """Returns FaceInfo (re-uses the last result on skipped frames) or None."""
        self._frame += 1
        if self._frame % max(1, config.FACE_EVERY_N_FRAMES) != 0:
            return self.last
        ts = int(timestamp_ms)
        if ts <= self._last_ts:
            ts = self._last_ts + 1
        self._last_ts = ts
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        t0 = time.perf_counter()
        res = self.detector.detect_for_video(image, ts)
        self.last_ms = (time.perf_counter() - t0) * 1000.0
        if not res.face_landmarks:
            self.last = None
            return None
        h, w = rgb.shape[:2]
        lm = res.face_landmarks[0]
        scores = {c.category_name: c.score for c in res.face_blendshapes[0]} if res.face_blendshapes else {}

        def pt(i):
            return (lm[i].x * w, lm[i].y * h)

        a = np.array(pt(EYE_A[2])) if len(lm) > 473 else (np.array(pt(EYE_A[0])) + np.array(pt(EYE_A[1]))) / 2
        b = np.array(pt(EYE_B[2])) if len(lm) > 473 else (np.array(pt(EYE_B[0])) + np.array(pt(EYE_B[1]))) / 2
        size = float(np.linalg.norm(np.array(pt(EYE_A[0])) - np.array(pt(EYE_A[1]))))
        # MediaPipe blendshapes are named from the person's point of view; landmark
        # 33/133 is the person's right eye, 362/263 the left eye.
        self.last = FaceInfo(scores.get("eyeBlinkRight", 0.0), scores.get("eyeBlinkLeft", 0.0),
                             (float(a[0]), float(a[1])), (float(b[0]), float(b[1])), size)
        return self.last

    def close(self):
        self.detector.close()


class WinkDetector:
    """One eye closed while the other stays open, held briefly = a wink.
    Normal blinks (both eyes) and one-frame glitches are ignored."""

    def __init__(self):
        self.since = None
        self.which = None
        self.fired = False
        self.last_fire = -10.0

    def update(self, face, now):
        if face is None:
            self.since, self.fired = None, False
            return None
        closed, opened = config.WINK_CLOSED, config.WINK_OPEN
        which = None
        if face.blink_a >= closed and face.blink_b <= opened:
            which = "a"
        elif face.blink_b >= closed and face.blink_a <= opened:
            which = "b"
        if which is None:
            self.since, self.which, self.fired = None, None, False
            return None
        if which != self.which:
            self.since, self.which, self.fired = now, which, False
        if (not self.fired and now - self.since >= config.WINK_HOLD
                and now - self.last_fire >= config.WINK_COOLDOWN):
            self.fired = True
            self.last_fire = now
            return face.eye_a if which == "a" else face.eye_b
        return None
