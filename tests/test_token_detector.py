import sys
import os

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

detections = detect_tokens(frame)

print("Detected tokens:")
for detection in detections:
    print(detection)

    x, y, w, h = detection["bbox"]
    token_type = detection["type"]
    colour = BOX_COLOURS.get(token_type, (255, 255, 255))

    cv2.rectangle(frame, (x, y), (x + w, y + h), colour, 2)
    cv2.putText(
        frame,
        token_type,
        (x, y - 5),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        colour,
        2,
    )

cv2.imwrite("token_debug_output.png", frame)
print("Saved result as token_debug_output.png")