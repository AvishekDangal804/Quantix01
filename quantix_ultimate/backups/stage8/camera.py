"""
QUANTIX ULTIMATE - Stage 7
camera.py - webcam capture on a background thread + real FPS measurement.

The capture thread always keeps only the newest frame, so the app never
works on stale frames when processing is slower than the camera.
"""

import platform
import threading
import time
from collections import deque

import cv2

import config


class FPSCounter:
    """Measures real frames per second over a short sliding window."""

    def __init__(self, window=1.0):
        self.window = window
        self.stamps = deque()

    def tick(self, now=None):
        now = time.perf_counter() if now is None else now
        self.stamps.append(now)
        while self.stamps and now - self.stamps[0] > self.window:
            self.stamps.popleft()

    @property
    def fps(self):
        if len(self.stamps) < 2:
            return 0.0
        span = self.stamps[-1] - self.stamps[0]
        return (len(self.stamps) - 1) / span if span > 0 else 0.0


def _open_capture(source):
    """Try DirectShow first on Windows (fast start), then the default backend."""
    if isinstance(source, int) and platform.system() == "Windows":
        cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
        if cap.isOpened():
            return cap, "DirectShow"
        cap.release()
    cap = cv2.VideoCapture(source)
    if cap.isOpened():
        return cap, "default"
    cap.release()
    return None, None


class Camera:
    """Threaded webcam.

    source: camera index (0, 1, ...) or a video file path (used for testing).
    """

    def __init__(self, source=None, width=None, height=None, fps=None):
        self.source = config.CAMERA_INDEX if source is None else source
        self.req_width = width or config.CAMERA_WIDTH
        self.req_height = height or config.CAMERA_HEIGHT
        self.req_fps = fps or config.CAMERA_FPS

        self.cap = None
        self.backend = None
        self.width = 0
        self.height = 0

        self._lock = threading.Lock()
        self._frame = None
        self._frame_id = 0
        self._frame_time = 0.0            # perf_counter when the frame arrived (Stage 8)
        self._running = False
        self._thread = None
        self._failures = 0
        self.fps_counter = FPSCounter()
        self.error = None

    # ------------------------------------------------------------ start / stop
    def start(self):
        self.cap, self.backend = _open_capture(self.source)
        if self.cap is None:
            self.error = (
                f"Camera {self.source} could not be opened. "
                "Close other apps using the webcam (Zoom, Teams, OBS virtual "
                "camera) or try --camera 1."
            )
            return False

        if isinstance(self.source, int):
            if config.CAMERA_USE_MJPG:
                self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.req_width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.req_height)
            self.cap.set(cv2.CAP_PROP_FPS, self.req_fps)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        ok, frame = self.cap.read()
        if not ok or frame is None:
            self.error = "Camera opened but returned no image."
            self.cap.release()
            self.cap = None
            return False

        # Real size, which may differ from what was requested.
        self.height, self.width = frame.shape[:2]
        with self._lock:
            self._frame = frame
            self._frame_id = 1
            self._frame_time = time.perf_counter()

        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def _loop(self):
        is_file = not isinstance(self.source, int)
        delay = 1.0 / self.req_fps if is_file else 0.0
        while self._running:
            ok, frame = self.cap.read()
            if not ok or frame is None:
                if is_file:                       # loop test videos
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                self._failures += 1
                if self._failures > 60:
                    self.error = "Camera stopped sending frames."
                    self._running = False
                time.sleep(0.01)
                continue
            self._failures = 0
            arrived = time.perf_counter()
            with self._lock:
                self._frame = frame
                self._frame_id += 1
                self._frame_time = arrived
            self.fps_counter.tick(arrived)
            if delay:
                time.sleep(delay)

    def read(self):
        """Returns (frame_id, frame). frame_id only grows when a new frame arrived."""
        with self._lock:
            if self._frame is None:
                return 0, None
            return self._frame_id, self._frame

    def read_timed(self):
        """Stage 8: (frame_id, frame, arrival_time) for latency measurement."""
        with self._lock:
            return self._frame_id, self._frame, self._frame_time

    @property
    def running(self):
        return self._running

    @property
    def fps(self):
        return self.fps_counter.fps

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        if self.cap is not None:
            self.cap.release()
            self.cap = None
