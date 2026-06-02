"""
Scene detector — estimates lane position and detects dynamic RTSE events.

Owner: Member C

Public interface:
    detect_scene(front_frame, back_frame) -> dict

Returned dict (all keys always present):
    {
        'lane_center_offset':    float,  # pixels; negative = car left of frame centre
        'trailing_car_detected': bool,   # large vehicle approaching from behind
        'brightness_low':        bool,   # mean brightness below threshold
    }

Tune threshold constants in config.py against live simulator footage.
"""

import cv2
import numpy as np

from config import (
    LOW_BRIGHTNESS_THRESHOLD,
    LANE_CENTER_PIXEL,
    TRAILING_CAR_MIN_AREA_RATIO,
    TRAILING_CAR_WIDTH_RATIO,
)


def detect_scene(
    front_frame: np.ndarray | None,
    back_frame: np.ndarray | None,
) -> dict:
    """
    Analyse front and back camera frames to produce scene state.

    Args:
        front_frame: BGR frame from the front camera (or None if not yet available).
        back_frame:  BGR frame from the back camera (or None if not yet available).

    Returns:
        Scene state dict with all keys present regardless of input availability.
    """
    result = {
        'lane_center_offset': 0.0,
        'trailing_car_detected': False,
        'brightness_low': False,
    }

    if front_frame is not None:
        result['lane_center_offset'] = _estimate_lane_offset(front_frame)
        result['brightness_low'] = _check_low_brightness(front_frame)

    if back_frame is not None:
        result['trailing_car_detected'] = _detect_trailing_car(back_frame)

    return result


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _estimate_lane_offset(frame: np.ndarray) -> float:
    """
    Estimate the car's horizontal offset from the road centre.

    Uses edge detection on the bottom third of the frame to locate lane markings.
    Positive value → detected road centre is right of frame centre (car drifts left).
    Negative value → detected road centre is left of frame centre (car drifts right).
    """
    h, w = frame.shape[:2]
    # Focus on the bottom third where road markings are most visible
    roi = frame[int(h * 0.65):h, :]

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)

    col_sums = np.sum(edges, axis=0).astype(float)
    max_sum = float(np.max(col_sums))
    if max_sum == 0.0:
        return 0.0

    lane_cols = np.where(col_sums > max_sum * 0.3)[0]
    if len(lane_cols) == 0:
        return 0.0

    detected_centre = float(np.mean(lane_cols))
    return detected_centre - float(LANE_CENTER_PIXEL)


def _check_low_brightness(frame: np.ndarray) -> bool:
    """Return True if mean frame brightness is below the configured threshold."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray)) < LOW_BRIGHTNESS_THRESHOLD


def _detect_trailing_car(back_frame: np.ndarray) -> bool:
    """
    Detect a large vehicle approaching from behind.

    Looks for a wide, tall contour that occupies a significant fraction of
    the back camera frame — characteristic of a trailing car close behind.
    """
    h, w = back_frame.shape[:2]
    min_area = h * w * TRAILING_CAR_MIN_AREA_RATIO

    gray = cv2.cvtColor(back_frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 30, 100)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        area = float(cv2.contourArea(cnt))
        if area < min_area:
            continue
        _x, _y, bw, bh = cv2.boundingRect(cnt)
        if bw >= w * TRAILING_CAR_WIDTH_RATIO and bh >= h * 0.3:
            return True

    return False
