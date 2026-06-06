"""
Token detector — detects green, red, and yellow tokens in a camera frame.

Owner: Member B

Public interface:
    detect_tokens(frame: np.ndarray) -> list[dict]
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


def detect_tokens(frame: np.ndarray) -> list[dict]:
    """
    Detect coloured tokens in a BGR frame using HSV colour segmentation.

    Args:
        frame: BGR image as a numpy array.

    Returns:
        List of detection dicts sorted by area descending.
    """

    # 1. Safety check
    if frame is None:
        return []

    if not isinstance(frame, np.ndarray) or frame.size == 0:
        return []

    # Make sure frame has 3 colour channels
    if len(frame.shape) != 3 or frame.shape[2] != 3:
        return []

    # 2. Convert BGR frame to HSV
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    # 3. Create masks for each token colour
    green_mask = cv2.inRange(
        hsv,
        np.array(GREEN_HSV_LOWER, dtype=np.uint8),
        np.array(GREEN_HSV_UPPER, dtype=np.uint8),
    )

    red_mask_1 = cv2.inRange(
        hsv,
        np.array(RED_HSV_LOWER1, dtype=np.uint8),
        np.array(RED_HSV_UPPER1, dtype=np.uint8),
    )

    red_mask_2 = cv2.inRange(
        hsv,
        np.array(RED_HSV_LOWER2, dtype=np.uint8),
        np.array(RED_HSV_UPPER2, dtype=np.uint8),
    )

    # Red needs two masks because red wraps around the HSV hue boundary
    red_mask = cv2.bitwise_or(red_mask_1, red_mask_2)

    yellow_mask = cv2.inRange(
        hsv,
        np.array(YELLOW_HSV_LOWER, dtype=np.uint8),
        np.array(YELLOW_HSV_UPPER, dtype=np.uint8),
    )

    # 4. Extract detections from each mask
    detections = []
    detections.extend(_extract_detections(green_mask, "green"))
    detections.extend(_extract_detections(red_mask, "red"))
    detections.extend(_extract_detections(yellow_mask, "yellow"))

    # 5. Sort largest-area first
    detections.sort(key=lambda item: item["area"], reverse=True)

    return detections


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _extract_detections(mask: np.ndarray, token_type: str) -> list[dict]:
    """
    Find contours in a binary mask and return qualifying detection dicts.
    """

    results = []

    if mask is None or mask.size == 0:
        return results

    # Clean small noise from the mask
    cleaned_mask = _clean_mask(mask)

    # Find outer contours only
    contours, _ = cv2.findContours(
        cleaned_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    frame_height, frame_width = mask.shape[:2]

    for contour in contours:
        area = cv2.contourArea(contour)

        # Ignore very small noise
        if area < MIN_TOKEN_AREA:
            continue

        x, y, w, h = cv2.boundingRect(contour)

        # Avoid invalid boxes
        if w <= 0 or h <= 0:
            continue

        center_x = x + w // 2
        center_y = y + h // 2

        # Ignore HUD / score area at the top
        if center_y < frame_height * 0.25:
            continue

        # Ignore very bottom area where the player's car appears
        if center_y > frame_height * 0.90:
            continue

        # Ignore objects too close to the left or right screen edge
        if center_x < frame_width * 0.08 or center_x > frame_width * 0.92:
            continue

        # Tokens are usually round-ish, not long flat lines
        aspect_ratio = w / float(h)

        if aspect_ratio < 0.45 or aspect_ratio > 2.2:
            continue

        # Ignore very large coloured objects such as car body or road border
        frame_area = frame_width * frame_height

        if area > frame_area * 0.02:
            continue

        detection = {
            "type": token_type,
            "center": (int(center_x), int(center_y)),
            "area": float(area),
            "bbox": (int(x), int(y), int(w), int(h)),
        }

        results.append(detection)

    return results


def _clean_mask(mask: np.ndarray) -> np.ndarray:
    """
    Remove small noise and fill small holes in the binary mask.
    """

    kernel = np.ones((3, 3), np.uint8)

    # Remove tiny white dots
    opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    # Fill small black holes inside detected token area
    closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel)

    return closed