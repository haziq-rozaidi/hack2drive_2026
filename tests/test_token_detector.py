import sys
import os
import numpy as np
import cv2

# Ensure project root is on sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from perception.token_detector import detect_tokens


BOX_COLOURS = {
    "green": (0, 255, 0),
    "red": (0, 0, 255),
    "yellow": (0, 255, 255),
}


image_path = "front_test.png"
frame = cv2.imread(image_path)

if frame is None:
    print("Could not read image. Using mock frame instead.")
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    frame[0:10, 0:10] = [255, 255, 255] # pass brightness test
    frame[200:280, 280:360] = [0, 255, 0] # green token

# =====================================================
# NORMAL MODE TEST
# =====================================================
detections = detect_tokens(
    frame,
    police_mode=False,
    golden_lane_active=False,
    golden_lane_number=None
)

frame_normal = frame.copy()

for detection in detections:
    print(detection)

    x, y, w, h = detection["bbox"]
    token_type = detection["type"]

    colour = BOX_COLOURS.get(token_type, (255, 255, 255))

    cv2.rectangle(frame_normal, (x, y), (x + w, y + h), colour, 2)
    cv2.putText(frame_normal, token_type, (x, y - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, colour, 2)

cv2.imwrite("token_debug_output.png", frame_normal)


# =====================================================
# POLICE MODE TEST
# =====================================================
print("\n===== POLICE MODE =====")

frame_police = frame.copy()

detections_police = detect_tokens(
    frame_police,
    police_mode=True,
    golden_lane_active=False,
    golden_lane_number=None
)

for detection in detections_police:
    print(detection)

    x, y, w, h = detection["bbox"]
    token_type = detection["type"]

    colour = BOX_COLOURS.get(token_type, (255, 255, 255))

    label = token_type
    if detection.get("priority"):
        label += " PRIORITY"

    cv2.rectangle(frame_police, (x, y), (x + w, y + h), colour, 2)
    cv2.putText(frame_police, label, (x, y - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, colour, 2)

cv2.imwrite("token_debug_police.png", frame_police)


# =====================================================
# DARK FRAME TEST
# =====================================================
print("\n===== DARK FRAME TEST =====")

dark = np.zeros_like(frame)

dark_result = detect_tokens(
    dark,
    police_mode=True,
    golden_lane_active=False,
    golden_lane_number=None
)

print("Dark frame result:", dark_result)

# =====================================================
# PHASE 3 TESTS (MOCK DATA)
# =====================================================
print("\n===== PHASE 3 TESTS =====")
from perception.token_detector import get_recent_collections

# Mock frame 640x480 with gray background to pass brightness threshold
mock_frame = np.full((480, 640, 3), 100, dtype=np.uint8)
# Add a green token in Lane 2 (center ~ 320, 240) -> BGR (0, 255, 0)
mock_frame[200:280, 280:360] = [0, 255, 0]
# Add a green token in Lane 1 (center ~ 100, 240)
mock_frame[200:280, 60:140] = [0, 255, 0]

# Force brightness > threshold
mock_frame[0:10, 0:10] = [255, 255, 255]

# Frame 1: Warm-up
d1 = detect_tokens(mock_frame, police_mode=False, golden_lane_active=True, golden_lane_number=2)
print("Warm-up detections:", len(d1))
for d in d1:
    lane_text = "Lane 2" if d["center"][0] > 213 and d["center"][0] < 426 else "Lane 1"
    print(f"Token at {lane_text} in_golden_lane:", d.get("in_golden_lane"))

# Frame 2: Same frame, filter applies
d2 = detect_tokens(mock_frame, police_mode=False, golden_lane_active=True, golden_lane_number=2)
print("Stable detections:", len(d2))

# Frame 3: Token moves to bottom (y=400, area=6400)
mock_frame.fill(100)
mock_frame[360:440, 280:360] = [0, 255, 0]
d3 = detect_tokens(mock_frame, police_mode=False, golden_lane_active=True, golden_lane_number=2)
print("Frame 3 detections:", len(d3))

# Frame 4: Token disappears (collected)
mock_frame.fill(100)
d4 = detect_tokens(mock_frame, police_mode=False, golden_lane_active=True, golden_lane_number=2)
print("Frame 4 detections:", len(d4))
collected = get_recent_collections()
print("Collected events:", collected)