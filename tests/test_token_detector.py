import sys
import os
import numpy as np

# Ensure the project root is on sys.path when this script is run directly
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cv2

from perception.token_detector import detect_tokens


BOX_COLOURS = {
    "green": (0, 255, 0),
    "red": (0, 0, 255),
    "yellow": (0, 255, 255),
}


image_path = "front_test.png"
frame = cv2.imread(image_path)

if frame is None:
    print("Could not read image. Make sure front_test.png is in the main project folder.")
    exit()

detections = detect_tokens(frame, police_mode=False)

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
# POLICE MODE TEST (PHASE 2 REQUIRED)
# =====================================================
print("\n===== POLICE MODE =====")

frame_police = frame.copy()

detections_police = detect_tokens(frame_police, police_mode=True)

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
# DARK FRAME TEST (REQUIRED EDGE CASE)
# =====================================================
print("\n===== DARK FRAME TEST =====")

dark = np.zeros_like(frame)
dark_result = detect_tokens(dark, police_mode=True)

print("Dark frame result:", dark_result)