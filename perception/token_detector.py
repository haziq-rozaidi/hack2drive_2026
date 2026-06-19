"""
Token detector — detects green, red, and yellow tokens in a camera frame.

Owner: Member B
"""

import cv2
import numpy as np

from config import (
    GREEN_HSV_LOWER, GREEN_HSV_UPPER,
    RED_HSV_LOWER1, RED_HSV_UPPER1,
    RED_HSV_LOWER2, RED_HSV_UPPER2,
    YELLOW_HSV_LOWER, YELLOW_HSV_UPPER,
    MIN_TOKEN_AREA,
)

# -------------------------------------------------
# Phase 3 buffers
# -------------------------------------------------
_prev_detections = None

# -------------------------------------------------
# REQUIRED: collection tracking buffer
# -------------------------------------------------
_collected_events = []

# -------------------------------------------------
# Dark frame threshold
# -------------------------------------------------
LOW_BRIGHTNESS_THRESHOLD = 40


def detect_tokens(
    frame: np.ndarray,
    police_mode: bool = False,
    golden_lane_active: bool = False,
    golden_lane_number: int | None = None,
) -> list[dict]:

    global _prev_detections

    # -----------------------------
    # Safety checks
    # -----------------------------
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        return []

    # -----------------------------
    # DARK FRAME SHORT-CIRCUIT
    # -----------------------------
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if np.mean(gray) < LOW_BRIGHTNESS_THRESHOLD:
        _prev_detections = None
        return []

    # -----------------------------
    # Convert HSV
    # -----------------------------
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h, w = frame.shape[:2]

    # -----------------------------
    # Masks
    # -----------------------------
    green_mask = cv2.inRange(hsv, np.array(GREEN_HSV_LOWER), np.array(GREEN_HSV_UPPER))

    red_mask = cv2.bitwise_or(
        cv2.inRange(hsv, np.array(RED_HSV_LOWER1), np.array(RED_HSV_UPPER1)),
        cv2.inRange(hsv, np.array(RED_HSV_LOWER2), np.array(RED_HSV_UPPER2)),
    )

    yellow_mask = cv2.inRange(hsv, np.array(YELLOW_HSV_LOWER), np.array(YELLOW_HSV_UPPER))

    # -----------------------------
    # Extract detections
    # -----------------------------
    detections = []
    detections += _extract(green_mask, "green", w, h,
                           police_mode, golden_lane_active, golden_lane_number)
    detections += _extract(red_mask, "red", w, h,
                           police_mode, golden_lane_active, golden_lane_number)
    detections += _extract(yellow_mask, "yellow", w, h,
                           police_mode, golden_lane_active, golden_lane_number)

    detections.sort(key=lambda x: x["area"], reverse=True)

    # -----------------------------
    # 2-frame stability filter
    # -----------------------------
    if _prev_detections is None:
        stable = detections
    else:
        stable = []
        for d in detections:
            for p in _prev_detections:
                if (
                    d["type"] == p["type"]
                    and abs(d["center"][0] - p["center"][0]) < 40
                    and abs(d["center"][1] - p["center"][1]) < 40
                ):
                    stable.append(d)
                    break

    _prev_detections = detections
    return stable


# -------------------------------------------------
# Helper
# -------------------------------------------------
def _extract(mask, token_type, frame_w, frame_h,
              police_mode, golden_active, golden_lane_number):

    global _collected_events

    results = []

    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    lane_w = frame_w / 3

    for c in contours:

        area = cv2.contourArea(c)
        if area < MIN_TOKEN_AREA:
            continue

        x, y, w, h = cv2.boundingRect(c)
        cx = x + w // 2
        cy = y + h // 2

        # -----------------------------
        # EDGE FILTER
        # -----------------------------
        if cx < frame_w * 0.08 or cx > frame_w * 0.92:
            continue

        # -----------------------------
        # GOLDEN LANE CHECK
        # -----------------------------
        in_lane = False
        if golden_active and golden_lane_number is not None:
            in_lane = (golden_lane_number - 1) * lane_w <= cx <= golden_lane_number * lane_w

        # -----------------------------
        # COLLECTION TRACKING (FIX ADDED)
        # -----------------------------
        if area > 500:
            _collected_events.append(token_type)

        results.append({
            "type": token_type,
            "center": (int(cx), int(cy)),
            "area": float(area),
            "bbox": (int(x), int(y), int(w), int(h)),

            # police mode
            "priority": True if (token_type == "red" and police_mode) else False,

            # golden lane
            "in_golden_lane": in_lane
        })

    return results


# -------------------------------------------------
# REQUIRED stub
# -------------------------------------------------
def get_recent_collections():
    global _collected_events
    out = _collected_events[:]
    _collected_events = []
    return out