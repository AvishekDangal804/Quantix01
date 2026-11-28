
import cv2
import mediapipe as mp
import numpy as np
import time
import math
import random

from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_PATH = "hand_landmarker.task"
WINDOW_NAME = "QUANTIX - STAGE 6.2 EASY CONTROL"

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
    {"name": "CUBE", "type": "cube",
     "x": 260, "y": 280, "size": 60,
     "scale": 1.0, "ax": 0.3, "ay": 0.3},

    {"name": "SPHERE", "type": "sphere",
     "x": 480, "y": 280, "size": 60,
     "scale": 1.0, "ax": 0.3, "ay": 0.3},

    {"name": "PYRAMID", "type": "pyramid",
     "x": 700, "y": 280, "size": 65,
     "scale": 1.0, "ax": 0.3, "ay": 0.3}
]

selected_index = 0
grabbed = False
grab_offset = (0, 0)
previous_hand = None

menu_open = False
menu_items = ["CUBE", "SPHERE", "PYRAMID", "RESET"]
menu_hover = -1
menu_dwell_start = None
menu_dwell_item = -1

particles = []

for _ in range(100):
    particles.append({
        "x": random.randint(0, 960),
        "y": random.randint(0, 540),
        "speed": random.uniform(0.3, 1.5),
        "radius": random.randint(1, 3),
        "phase": random.uniform(0, 6.28)
    })


def draw_hand(frame, landmarks):
    h, w, _ = frame.shape
    points = []

    for lm in landmarks:
        points.append((int(lm.x * w), int(lm.y * h)))

    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, points[a], points[b],
                 CYAN, 2, cv2.LINE_AA)

    for i, p in enumerate(points):
        radius = 6 if i in [4, 8, 12, 16, 20] else 3
        cv2.circle(frame, p, radius, WHITE, -1, cv2.LINE_AA)

    return points


def draw_particles(frame, selected_obj):
    h, w, _ = frame.shape
    t = time.perf_counter()

    for p in particles:
        p["y"] -= p["speed"]

        if p["y"] < 0:
            p["y"] = h
            p["x"] = random.randint(0, w)

        x = int(p["x"] + math.sin(t + p["phase"]) * 8)
        y = int(p["y"])

        cv2.circle(frame, (x, y), p["radius"],
                   CYAN, -1, cv2.LINE_AA)

    if selected_obj is not None:
        cx = selected_obj["x"]
        cy = selected_obj["y"]
        radius = int(
            selected_obj["size"] * selected_obj["scale"] * 1.5
        )

        for i in range(12):
            angle = t * 1.5 + i * (2 * math.pi / 12)

            px = int(cx + math.cos(angle) * radius)
            py = int(cy + math.sin(angle) * radius)

            cv2.circle(frame, (px, py), 3,
                       PURPLE, -1, cv2.LINE_AA)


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
        perspective = 3.5 / max(
            1.5, 3.5 - vz / max(1, obj["size"])
        )

        px = int(obj["x"] + vx * perspective)
        py = int(obj["y"] + vy * perspective)

        projected.append((px, py))

    glow = np.zeros_like(frame)

    for a, b in edges:
        cv2.line(glow, projected[a], projected[b],
                 BLUE, 12, cv2.LINE_AA)

    frame[:] = cv2.addWeighted(frame, 1, glow, 0.25, 0)

    line_color = YELLOW if selected else CYAN

    for a, b in edges:
        cv2.line(frame, projected[a], projected[b],
                 line_color, 2, cv2.LINE_AA)

    for p in projected:
        cv2.circle(frame, p, 3, WHITE, -1, cv2.LINE_AA)

    if selected:
        radius = int(obj["size"] * obj["scale"] * 1.65)

        cv2.circle(frame, (obj["x"], obj["y"]),
                   radius, GREEN, 1, cv2.LINE_AA)

    cv2.putText(
        frame, obj["name"],
        (obj["x"] - 45,
         obj["y"] + int(obj["size"] * obj["scale"] * 2)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55, WHITE, 1, cv2.LINE_AA
    )


def draw_menu(frame, fingertip=None, progress=0):
    global menu_hover

    x, y = 20, 115
    width, height = 225, 230

    cv2.rectangle(frame, (x,y), (x+width,y+height),
                  (15,25,35), -1)

    cv2.rectangle(frame, (x,y), (x+width,y+height),
                  CYAN, 2, cv2.LINE_AA)

    cv2.putText(frame, "HOLOGRAPHIC MENU",
                (x+12,y+25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55, CYAN, 1)

    menu_hover = -1

    for i, item in enumerate(menu_items):
        top = y + 42 + i * 45
        bottom = top + 36

        if fingertip is not None:
            fx, fy = fingertip

            if x+5 <= fx <= x+width-5 and top <= fy <= bottom:
                menu_hover = i

        active = (i == menu_hover)
        color = GREEN if active else WHITE

        if active:
            cv2.rectangle(frame, (x+7,top),
                          (x+width-7,bottom),
                          (40,65,65), -1)

        cv2.rectangle(frame, (x+7,top),
                      (x+width-7,bottom),
                      CYAN if active else BLUE, 1)

        cv2.putText(frame, item,
                    (x+20,top+24),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, color, 1)

        if active and progress > 0:
            bar_width = int((width - 20) * min(progress, 1))

            cv2.rectangle(
                frame,
                (x+10, bottom-4),
                (x+10+bar_width, bottom-1),
                GREEN, -1
            )

    return menu_hover


def reset_objects():
    defaults = [
        (260, 280),
        (480, 280),
        (700, 280)
    ]

    for obj, position in zip(objects, defaults):
        obj["x"], obj["y"] = position
        obj["scale"] = 1.0
        obj["ax"] = 0.3
        obj["ay"] = 0.3


def draw_hud(frame, status):
    h, w, _ = frame.shape

    cv2.rectangle(frame, (0,0), (w,85), (10,10,10), -1)

    cv2.putText(frame, "QUANTIX",
                (25,42), cv2.FONT_HERSHEY_DUPLEX,
                1, CYAN, 2)

    cv2.putText(frame, "EASY HOLOGRAPHIC CONTROL",
                (w-390,40), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, WHITE, 1)

    selected_name = (
        objects[selected_index]["name"]
        if selected_index is not None else "NONE"
    )

    cv2.putText(frame, f"ACTIVE OBJECT: {selected_name}",
                (25,70), cv2.FONT_HERSHEY_SIMPLEX,
                0.45, GREEN, 1)

    cv2.rectangle(frame, (0,h-48), (w,h), (10,10,10), -1)

    cv2.putText(
        frame,
        "2 FINGERS: MENU | POINT + HOLD: SELECT | OPEN: ROTATE | SPREAD: ZOOM",
        (15,h-17), cv2.FONT_HERSHEY_SIMPLEX,
        0.38, WHITE, 1
    )

    cv2.putText(frame, status,
                (w-240,h-17), cv2.FONT_HERSHEY_SIMPLEX,
                0.42, GREEN, 1)


def main():
    global selected_index, grabbed
    global grab_offset, previous_hand
    global menu_open, menu_hover
    global menu_dwell_start, menu_dwell_item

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

    print("QUANTIX STAGE 6.2 STARTED")
    print("Show index and middle fingers to open menu.")
    print("Then fold middle finger and point at an option.")
    print("Hold your index finger over an option for 1 second.")
    print("No pinch required for menu selection.")
    print("Open hand rotates. Spread fingers zoom.")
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
                fingertip = None
                pinch = False
                menu_gesture = False
                point_gesture = False

                if results.hand_landmarks:
                    landmarks = results.hand_landmarks[0]
                    points = draw_hand(frame, landmarks)

                    thumb = points[4]
                    index = points[8]
                    palm = points[9]

                    fingertip = index
                    distance = math.dist(thumb, index)

                    pinch = distance < w * 0.055

                    index_up = points[8][1] < points[6][1]
                    middle_up = points[12][1] < points[10][1]
                    ring_down = points[16][1] > points[14][1]
                    pinky_down = points[20][1] > points[18][1]

                    menu_gesture = (
                        index_up and middle_up
                        and ring_down and pinky_down
                    )

                    point_gesture = (
                        index_up and not middle_up
                        and ring_down and pinky_down
                    )

                    # Open menu with two fingers
                    if menu_gesture and not menu_open:
                        menu_open = True
                        grabbed = False
                        previous_hand = None
                        menu_dwell_start = None
                        menu_dwell_item = -1
                        status = "MENU OPEN"

                    if menu_open:

                        if menu_gesture:
                            draw_menu(frame, None)
                            status = "NOW POINT WITH INDEX FINGER"

                        elif point_gesture:
                            menu_hover = draw_menu(frame, fingertip)

                            if menu_hover != -1:

                                if menu_dwell_item != menu_hover:
                                    menu_dwell_item = menu_hover
                                    menu_dwell_start = time.perf_counter()

                                elapsed = (
                                    time.perf_counter() - menu_dwell_start
                                )

                                progress = min(elapsed / 1.0, 1.0)

                                draw_menu(
                                    frame, fingertip, progress
                                )

                                status = "HOLD TO SELECT"

                                if elapsed >= 1.0:

                                    if menu_hover == 0:
                                        selected_index = 0
                                        status = "CUBE SELECTED"

                                    elif menu_hover == 1:
                                        selected_index = 1
                                        status = "SPHERE SELECTED"

                                    elif menu_hover == 2:
                                        selected_index = 2
                                        status = "PYRAMID SELECTED"

                                    elif menu_hover == 3:
                                        reset_objects()
                                        status = "OBJECTS RESET"

                                    menu_open = False
                                    menu_dwell_start = None
                                    menu_dwell_item = -1
                                    menu_hover = -1
                                    previous_hand = None

                            else:
                                menu_dwell_start = None
                                menu_dwell_item = -1
                                status = "POINT AT AN OPTION"

                        else:
                            draw_menu(frame, None)
                            menu_dwell_start = None
                            menu_dwell_item = -1
                            status = "POINT WITH INDEX FINGER"

                    # Normal object controls
                    else:
                        center_x = (thumb[0] + index[0]) // 2
                        center_y = (thumb[1] + index[1]) // 2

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

                                    limit = (
                                        obj["size"] * obj["scale"] * 2.2
                                    )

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

                                obj["x"] = int(
                                    center_x + grab_offset[0]
                                )
                                obj["y"] = int(
                                    center_y + grab_offset[1]
                                )

                                status = "OBJECT GRABBED"
                            else:
                                status = "PINCH NEAR AN OBJECT"

                        elif spread:
                            grabbed = False
                            previous_hand = None

                            if selected_index is not None:
                                obj = objects[selected_index]

                                zoom_value = (
                                    (distance / w - 0.18) / 0.27
                                )

                                target_scale = (
                                    0.65 + zoom_value * 1.15
                                )

                                target_scale = max(
                                    0.65, min(1.8, target_scale)
                                )

                                obj["scale"] = (
                                    obj["scale"] * 0.75
                                    + target_scale * 0.25
                                )

                                status = "ZOOM ACTIVE"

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
                    obj["x"] = max(100, min(w-100, obj["x"]))
                    obj["y"] = max(130, min(h-130, obj["y"]))

                selected_obj = (
                    objects[selected_index]
                    if selected_index is not None else None
                )

                draw_particles(frame, selected_obj)

                for i, obj in enumerate(objects):
                    draw_object(
                        frame, obj, i == selected_index
                    )

                if menu_open:
                    draw_menu(frame, None) if not results.hand_landmarks else None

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
