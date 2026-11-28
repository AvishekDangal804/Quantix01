
import cv2
import mediapipe as mp
import numpy as np
import time
import math

from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_PATH = "hand_landmarker.task"
WINDOW_NAME = "QUANTIX - MULTI OBJECT CONTROL"

CYAN = (255, 220, 0)
BLUE = (255, 100, 0)
WHITE = (255, 255, 255)
GREEN = (0, 255, 100)
PURPLE = (220, 0, 255)
YELLOW = (0, 220, 255)

HAND_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),
    (0,5),(5,6),(6,7),(7,8),
    (5,9),(9,10),(10,11),(11,12),
    (9,13),(13,14),(14,15),(15,16),
    (13,17),(17,18),(18,19),(19,20),
    (0,17)
]

objects = [
    {
        "name": "CUBE",
        "type": "cube",
        "x": 260, "y": 280,
        "size": 60, "scale": 1.0,
        "ax": 0.3, "ay": 0.3
    },
    {
        "name": "SPHERE",
        "type": "sphere",
        "x": 480, "y": 280,
        "size": 60, "scale": 1.0,
        "ax": 0.3, "ay": 0.3
    },
    {
        "name": "PYRAMID",
        "type": "pyramid",
        "x": 700, "y": 280,
        "size": 65, "scale": 1.0,
        "ax": 0.3, "ay": 0.3
    }
]

selected_index = None
grabbed = False
grab_offset = (0, 0)
previous_hand = None


def draw_hand(frame, landmarks):
    h, w, _ = frame.shape
    points = []

    for lm in landmarks:
        points.append((int(lm.x * w), int(lm.y * h)))

    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, points[a], points[b], CYAN, 2, cv2.LINE_AA)

    for i, p in enumerate(points):
        radius = 6 if i in [4, 8, 12, 16, 20] else 3
        cv2.circle(frame, p, radius, WHITE, -1, cv2.LINE_AA)

    return points


def make_geometry(obj):
    size = obj["size"] * obj["scale"]
    kind = obj["type"]

    if kind == "cube":
        vertices = np.array([
            [-1,-1,-1], [1,-1,-1],
            [1,1,-1], [-1,1,-1],
            [-1,-1,1], [1,-1,1],
            [1,1,1], [-1,1,1]
        ], dtype=float) * size

        edges = [
            (0,1),(1,2),(2,3),(3,0),
            (4,5),(5,6),(6,7),(7,4),
            (0,4),(1,5),(2,6),(3,7)
        ]

        return vertices, edges

    if kind == "pyramid":
        vertices = np.array([
            [-1,-0.7,-1],
            [1,-0.7,-1],
            [1,-0.7,1],
            [-1,-0.7,1],
            [0,1.3,0]
        ], dtype=float) * size

        edges = [
            (0,1),(1,2),(2,3),(3,0),
            (0,4),(1,4),(2,4),(3,4)
        ]

        return vertices, edges

    # Sphere wireframe
    vertices = []
    edges = []
    segments = 16
    rings = 8

    for r in range(1, rings):
        latitude = math.pi * r / rings

        for s in range(segments):
            longitude = 2 * math.pi * s / segments

            x = size * math.sin(latitude) * math.cos(longitude)
            y = size * math.cos(latitude)
            z = size * math.sin(latitude) * math.sin(longitude)

            vertices.append([x, y, z])

    for r in range(rings - 1):
        for s in range(segments):
            current = r * segments + s
            next_s = r * segments + (s + 1) % segments

            edges.append((current, next_s))

            if r < rings - 2:
                edges.append((current, current + segments))

    return np.array(vertices, dtype=float), edges


def draw_object(frame, obj, selected):
    vertices, edges = make_geometry(obj)

    ax = obj["ax"]
    ay = obj["ay"]

    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)

    rotation_x = np.array([
        [1,0,0],
        [0,cx,-sx],
        [0,sx,cx]
    ])

    rotation_y = np.array([
        [cy,0,sy],
        [0,1,0],
        [-sy,0,cy]
    ])

    vertices = vertices @ rotation_y.T
    vertices = vertices @ rotation_x.T

    projected = []

    for vx, vy, vz in vertices:
        perspective = 3.5 / max(1.5, 3.5 - vz / max(1, obj["size"]))
        px = int(obj["x"] + vx * perspective)
        py = int(obj["y"] + vy * perspective)
        projected.append((px, py))

    glow = np.zeros_like(frame)

    for a, b in edges:
        cv2.line(
            glow, projected[a], projected[b],
            BLUE, 12, cv2.LINE_AA
        )

    frame[:] = cv2.addWeighted(frame, 1, glow, 0.25, 0)

    line_color = YELLOW if selected else CYAN

    for a, b in edges:
        cv2.line(
            frame, projected[a], projected[b],
            line_color, 2, cv2.LINE_AA
        )

    for p in projected:
        cv2.circle(frame, p, 3, WHITE, -1, cv2.LINE_AA)

    cv2.circle(
        frame, (obj["x"], obj["y"]),
        5, PURPLE, -1, cv2.LINE_AA
    )

    if selected:
        radius = int(obj["size"] * obj["scale"] * 1.65)

        cv2.circle(
            frame, (obj["x"], obj["y"]),
            radius, GREEN, 1, cv2.LINE_AA
        )

    cv2.putText(
        frame, obj["name"],
        (obj["x"] - 45, obj["y"] + int(obj["size"] * 2)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55, WHITE, 1, cv2.LINE_AA
    )


def draw_hud(frame, status):
    h, w, _ = frame.shape

    cv2.rectangle(frame, (0,0), (w,85), (10,10,10), -1)

    cv2.putText(
        frame, "QUANTIX",
        (25,42), cv2.FONT_HERSHEY_DUPLEX,
        1, CYAN, 2
    )

    cv2.putText(
        frame, "MULTI OBJECT INTERFACE",
        (w-350,40), cv2.FONT_HERSHEY_SIMPLEX,
        0.6, WHITE, 1
    )

    selected_name = (
        objects[selected_index]["name"]
        if selected_index is not None else "NONE"
    )

    cv2.putText(
        frame, f"SELECTED: {selected_name}",
        (25,70), cv2.FONT_HERSHEY_SIMPLEX,
        0.5, GREEN, 1
    )

    cv2.rectangle(frame, (0,h-48), (w,h), (10,10,10), -1)

    cv2.putText(
        frame,
        "PINCH: SELECT/MOVE | OPEN: ROTATE | SPREAD: ZOOM",
        (20,h-17), cv2.FONT_HERSHEY_SIMPLEX,
        0.48, WHITE, 1
    )

    cv2.putText(
        frame, status,
        (w-220,h-17), cv2.FONT_HERSHEY_SIMPLEX,
        0.5, GREEN, 1
    )


def main():
    global selected_index, grabbed
    global grab_offset, previous_hand

    options = vision.HandLandmarkerOptions(
        base_options=python.BaseOptions(
            model_asset_path=MODEL_PATH
        ),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.6
    )

    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

    if not camera.isOpened():
        camera.release()
        camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("Camera could not open.")
        return

    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 960)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 540)

    start = time.perf_counter()

    print("QUANTIX STAGE 5 STARTED")
    print("Three holographic objects loaded.")
    print("Pinch near an object to select and move.")
    print("Open hand to rotate selected object.")
    print("Spread fingers to zoom selected object.")
    print("Press Q to exit.")

    try:
        with vision.HandLandmarker.create_from_options(options) as detector:

            while True:
                success, frame = camera.read()

                if not success:
                    print("Camera frame unavailable.")
                    break

                frame = cv2.flip(frame, 1)
                h, w, _ = frame.shape

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                image = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb
                )

                timestamp = int(
                    (time.perf_counter() - start) * 1000
                )

                results = detector.detect_for_video(image, timestamp)

                status = "SYSTEM READY"

                if results.hand_landmarks:
                    points = draw_hand(
                        frame, results.hand_landmarks[0]
                    )

                    thumb = points[4]
                    index = points[8]
                    palm = points[9]

                    distance = math.dist(thumb, index)

                    center_x = (thumb[0] + index[0]) // 2
                    center_y = (thumb[1] + index[1]) // 2

                    pinch = distance < w * 0.055
                    spread = distance > w * 0.18

                    if pinch:
                        previous_hand = None

                        if not grabbed:
                            nearest = None
                            nearest_distance = float("inf")

                            for i, obj in enumerate(objects):
                                d = math.dist(
                                    (center_x, center_y),
                                    (obj["x"], obj["y"])
                                )

                                limit = obj["size"] * obj["scale"] * 2.2

                                if d < limit and d < nearest_distance:
                                    nearest = i
                                    nearest_distance = d

                            if nearest is not None:
                                selected_index = nearest
                                grabbed = True

                                obj = objects[selected_index]

                                grab_offset = (
                                    obj["x"] - center_x,
                                    obj["y"] - center_y
                                )

                        if grabbed and selected_index is not None:
                            obj = objects[selected_index]

                            target_x = center_x + grab_offset[0]
                            target_y = center_y + grab_offset[1]

                            obj["x"] = int(
                                obj["x"] * 0.65 + target_x * 0.35
                            )

                            obj["y"] = int(
                                obj["y"] * 0.65 + target_y * 0.35
                            )

                            status = "OBJECT MOVING"
                        else:
                            status = "PINCH NEAR AN OBJECT"

                    elif spread:
                        grabbed = False
                        previous_hand = None

                        if selected_index is not None:
                            obj = objects[selected_index]

                            zoom_value = (distance / w - 0.18) / 0.27

                            target_scale = 0.65 + zoom_value * 1.15
                            target_scale = max(
                                0.65, min(1.8, target_scale)
                            )

                            obj["scale"] = (
                                obj["scale"] * 0.75
                                + target_scale * 0.25
                            )

                            status = "ZOOM ACTIVE"
                        else:
                            status = "SELECT AN OBJECT FIRST"

                    else:
                        grabbed = False

                        if selected_index is not None:
                            if previous_hand is not None:
                                dx = palm[0] - previous_hand[0]
                                dy = palm[1] - previous_hand[1]

                                obj = objects[selected_index]

                                obj["ay"] += dx * 0.012
                                obj["ax"] += dy * 0.012

                                status = "ROTATION ACTIVE"

                        previous_hand = palm

                else:
                    grabbed = False
                    previous_hand = None

                for obj in objects:
                    obj["x"] = max(
                        100, min(w - 100, obj["x"])
                    )
                    obj["y"] = max(
                        130, min(h - 130, obj["y"])
                    )

                for i, obj in enumerate(objects):
                    draw_object(
                        frame,
                        obj,
                        i == selected_index
                    )

                draw_hud(frame, status)

                cv2.imshow(WINDOW_NAME, frame)

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    finally:
        camera.release()
        cv2.destroyAllWindows()
        print("QUANTIX SHUTDOWN")


if __name__ == "__main__":
    main()
