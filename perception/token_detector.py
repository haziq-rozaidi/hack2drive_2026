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
    LOW_BRIGHTNESS_THRESHOLD,
    LANE_BOUNDARY_FRACTIONS,
    COLLECTION_NEAR_Y,
    COLLECTION_PROXIMITY_AREA,
    NUM_LANES
)

# 2-frame history buffer
_prev_detections = None
_collected_events = []


def detect_tokens(
    frame: np.ndarray,
    police_mode: bool = False,
    golden_lane_active: bool = False,
    golden_lane_number: int | None = None,
) -> list[dict]:
    """
    Detect green, red, yellow tokens with stability filtering + police mode.
    Resizes incoming frames to standard 640x480 for resolution independence.
    """
    global _prev_detections, _collected_events

    # Safety checks
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        return []

    if len(frame.shape) != 3 or frame.shape[2] != 3:
        return []

    # Ensure frame is 640x480 for resolution-independent calculation
    if frame.shape[1] != 640 or frame.shape[0] != 480:
        frame = cv2.resize(frame, (640, 480))

    # Dark-frame short-circuit
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if float(np.mean(gray)) < LOW_BRIGHTNESS_THRESHOLD:
        _prev_detections = None
        return []

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    # -----------------------------
    # Masks
    # -----------------------------
    green_mask = cv2.inRange(
        hsv,
        np.array(GREEN_HSV_LOWER, dtype=np.uint8),
        np.array(GREEN_HSV_UPPER, dtype=np.uint8),
    )

    red_mask = cv2.bitwise_or(
        cv2.inRange(hsv, np.array(RED_HSV_LOWER1, dtype=np.uint8), np.array(RED_HSV_UPPER1, dtype=np.uint8)),
        cv2.inRange(hsv, np.array(RED_HSV_LOWER2, dtype=np.uint8), np.array(RED_HSV_UPPER2, dtype=np.uint8)),
    )

    yellow_mask = cv2.inRange(
        hsv,
        np.array(YELLOW_HSV_LOWER, dtype=np.uint8),
        np.array(YELLOW_HSV_UPPER, dtype=np.uint8),
    )

    # -----------------------------
    # Extract detections
    # -----------------------------
    detections = []
    detections += _extract(green_mask, "green", police_mode)
    detections += _extract(red_mask, "red", police_mode)
    detections += _extract(yellow_mask, "yellow", police_mode)

    # Sort by area (important for decision making)
    detections.sort(key=lambda x: x["area"], reverse=True)

    # -----------------------------
    # Token collection tracking
    # -----------------------------
    if _prev_detections is not None:
        for p in _prev_detections:
            if p["center"][1] > COLLECTION_NEAR_Y and p["area"] > COLLECTION_PROXIMITY_AREA:
                found = False
                for d in detections:
                    if (d["type"] == p["type"]
                            and abs(d["center"][0] - p["center"][0]) <= 50
                            and abs(d["center"][1] - p["center"][1]) <= 50):
                        found = True
                        break
                if not found:
                    _collected_events.append(p["type"])

    # -----------------------------
    # 2-frame stability filter
    # -----------------------------
    stable = []

    if _prev_detections is None:
        # Warm-up cycle: accept all detections without filtering
        stable = detections
    elif _prev_detections:
        for d in detections:
            for p in _prev_detections:
                if (
                    d["type"] == p["type"]
                    and abs(d["center"][0] - p["center"][0]) < 40
                    and abs(d["center"][1] - p["center"][1]) < 40
                ):
                    stable.append(d)
                    break
    else:
        stable = detections

    _prev_detections = detections

    # -----------------------------
    # Golden lane annotation
    # -----------------------------
    if golden_lane_active and golden_lane_number is not None and 1 <= golden_lane_number <= NUM_LANES:
        lane_idx = golden_lane_number - 1
        left_bound = frame.shape[1] * LANE_BOUNDARY_FRACTIONS[lane_idx]
        right_bound = frame.shape[1] * LANE_BOUNDARY_FRACTIONS[lane_idx + 1]
        for s in stable:
            if left_bound <= s["center"][0] < right_bound:
                s["in_golden_lane"] = True

    return stable


# -----------------------------
# Helper
# -----------------------------
def _extract(mask, token_type, police_mode):
    results = []

    # 3x3 kernel is much faster and cleaner
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    frame_height, frame_width = mask.shape[:2]

    for c in contours:
        area = cv2.contourArea(c)

        if area < MIN_TOKEN_AREA:
            continue

        x, y, w, h = cv2.boundingRect(c)

        cx = x + w // 2
        cy = y + h // 2

        # Ignore HUD / score area at the top
        if cy < frame_height * 0.25:
            continue

        # Ignore very bottom area where the player's car appears
        if cy > frame_height * 0.90:
            continue

        # Ignore objects too close to the left or right screen edge
        if cx < frame_width * 0.08 or cx > frame_width * 0.92:
            continue

        # Aspect ratio check to filter out long horizontal/vertical road borders
        aspect_ratio = w / float(h)
        if aspect_ratio < 0.45 or aspect_ratio > 2.2:
            continue

        results.append({
            "type": token_type,
            "center": (int(cx), int(cy)),
            "area": float(area),
            "bbox": (int(x), int(y), int(w), int(h)),
            "priority": True if (token_type == "red" and police_mode) else False,
            "in_golden_lane": False
        })

    return results


def get_recent_collections() -> list[str]:
    """
    Returns a list of token types collected since the last call and clears the tracking list.
    """
    global _collected_events
    collected = _collected_events
    _collected_events = []
    return collected