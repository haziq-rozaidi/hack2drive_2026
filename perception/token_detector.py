"""
Token detector — detects green, red, and yellow tokens in a camera frame.

Owner: Member B

Public interface:
    detect_tokens(frame: np.ndarray) -> list[dict]

Each returned dict:
    {
        'type':   'green' | 'red' | 'yellow',
        'center': (int, int),            # (x, y) pixel coordinates
        'area':   float,                 # contour area in pixels²
        'bbox':   (int, int, int, int),  # (x, y, w, h) bounding rectangle
    }

Results are sorted largest-area first (most relevant token first).

Tune the HSV bounds in config.py against live simulator footage.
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
        Empty list if frame is None or no tokens are found.
    """
    if frame is None:
        return []

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    detections: list[dict] = []

    # Green tokens (+10% speed)
    green_mask = cv2.inRange(hsv, np.array(GREEN_HSV_LOWER), np.array(GREEN_HSV_UPPER))
    detections += _extract_detections(green_mask, 'green')

    # Red tokens (-20% speed) — two HSV ranges because red wraps around hue 0/180
    red_mask = cv2.bitwise_or(
        cv2.inRange(hsv, np.array(RED_HSV_LOWER1), np.array(RED_HSV_UPPER1)),
        cv2.inRange(hsv, np.array(RED_HSV_LOWER2), np.array(RED_HSV_UPPER2)),
    )
    detections += _extract_detections(red_mask, 'red')

    # Yellow tokens (randomised effects)
    yellow_mask = cv2.inRange(hsv, np.array(YELLOW_HSV_LOWER), np.array(YELLOW_HSV_UPPER))
    detections += _extract_detections(yellow_mask, 'yellow')

    return sorted(detections, key=lambda d: d['area'], reverse=True)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _extract_detections(mask: np.ndarray, token_type: str) -> list[dict]:
    """Find contours in a binary mask and return qualifying detections."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    results: list[dict] = []
    for cnt in contours:
        area = float(cv2.contourArea(cnt))
        if area < MIN_TOKEN_AREA:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        center = (x + w // 2, y + h // 2)
        results.append({
            'type': token_type,
            'center': center,
            'area': area,
            'bbox': (x, y, w, h),
        })
    return results
