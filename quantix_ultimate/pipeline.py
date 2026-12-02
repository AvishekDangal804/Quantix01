"""
QUANTIX ULTIMATE - Stage 10.1
pipeline.py - runs the camera reading and the MediaPipe hand / face models in a
background thread, so the AI for the NEXT frame works while the main thread draws
the CURRENT one. On a laptop CPU this gives roughly 1.5x more frames per second.
(MediaPipe releases Python's lock while it runs, so the two really run in parallel.)
"""

import threading
import time

import cv2

import config


def scale_face(face, k):
    """Face points come back in the small detection image: map them to the frame."""
    from face import FaceInfo
    return FaceInfo(face.blink_a, face.blink_b, (face.eye_a[0] * k, face.eye_a[1] * k),
                    (face.eye_b[0] * k, face.eye_b[1] * k), face.eye_size * k)


class DetectPipeline:
    def __init__(self, cam, tracker, face_tracker, mirror, start, want_face):
        self.cam = cam
        self.tracker = tracker
        self.face_tracker = face_tracker
        self.mirror = mirror
        self.start_t = start
        self.want_face = want_face            # callable -> bool (visor switched on?)
        self.cond = threading.Condition()
        self.result = None                    # (seq, frame, hands, face, arrived, now, infer_ms)
        self.seq = 0
        self.error = None
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def set_camera(self, cam):
        self.cam = cam

    def _loop(self):
        last_id = -1
        while self.running:
            try:
                cam = self.cam
                fid, frame, arrived = cam.read_timed()
                if frame is None or fid == last_id:
                    time.sleep(0.002)
                    continue
                last_id = fid
                if self.mirror:
                    frame = cv2.flip(frame, 1)
                now = time.perf_counter()
                fh, fw = frame.shape[:2]
                if config.DETECT_WIDTH and fw > config.DETECT_WIDTH:
                    small = cv2.resize(frame, (config.DETECT_WIDTH, int(fh * config.DETECT_WIDTH / fw)),
                                       interpolation=cv2.INTER_AREA)
                else:
                    small = frame
                rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                ts = (now - self.start_t) * 1000.0
                hands = self.tracker.detect(rgb, ts)
                face = None
                if self.face_tracker is not None and self.want_face():
                    face = self.face_tracker.detect(rgb, ts)
                    if face is not None and small is not frame:
                        face = scale_face(face, fw / small.shape[1])
                with self.cond:
                    self.seq += 1
                    self.result = (self.seq, frame, hands, face, arrived, now,
                                   self.tracker.last_inference_ms)
                    self.cond.notify_all()
            except Exception as exc:                       # noqa: BLE001
                self.error = exc
                print(f"[pipeline] detection error: {exc!r}")
                time.sleep(0.05)

    def get(self, after_seq, timeout=0.05):
        """Newest result with seq > after_seq, or None after the timeout."""
        with self.cond:
            if self.result is None or self.result[0] <= after_seq:
                self.cond.wait(timeout)
            if self.result is not None and self.result[0] > after_seq:
                return self.result
        return None

    def stop(self):
        self.running = False
        self.thread.join(timeout=1.0)
