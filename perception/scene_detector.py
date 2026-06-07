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

AI assistance: generated with Claude (Anthropic) using docs/getting_started.md and docs/plan.md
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

    Returns a dict with ALL of the following keys always present:
        {
            'lane_center_offset':    float,  # pixels; negative=car left, positive=car right
            'trailing_car_detected': bool,
            'brightness_low':        bool,
        }
    """
    # Step 1: Safe defaults — returned as-is if cameras are not ready yet
    result = {
        'lane_center_offset':    0.0,
        'trailing_car_detected': False,
        'brightness_low':        False,
    }

    # Step 2: Front camera — lane offset + brightness
    if front_frame is not None:
        result['lane_center_offset'] = _estimate_lane_offset(front_frame)
        result['brightness_low']     = _check_low_brightness(front_frame)

    # Step 3: Back camera — trailing car
    if back_frame is not None:
        result['trailing_car_detected'] = _detect_trailing_car(back_frame)

    return result


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _estimate_lane_offset(frame: np.ndarray) -> float:
    """
    Estimate the car's horizontal offset from the road centre in pixels.

    Positive value -> detected road centre is right of frame centre (car drifts left).
    Negative value -> detected road centre is left of frame centre (car drifts right).
    """
    h, w = frame.shape[:2]

    # Step 1: Crop bottom 35% of frame — road markings are most visible here
    roi_start = int(h * 0.65)
    roi = frame[roi_start:, :]

    # Step 2: Greyscale -> blur -> Canny edges
    grey   = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(grey, (5, 5), 0)
    edges  = cv2.Canny(blurred, 50, 150)

    # Step 3: Sum edge pixels per column
    col_sums = np.sum(edges, axis=0)

    if col_sums.max() == 0:
        return 0.0

    # Step 4: Keep columns whose sum is at least 30% of the max
    threshold = col_sums.max() * 0.30
    lane_cols = np.where(col_sums >= threshold)[0]

    if len(lane_cols) == 0:
        return 0.0

    # Step 5: offset = mean of lane columns - expected centre pixel
    road_centre = float(np.mean(lane_cols))
    return road_centre - LANE_CENTER_PIXEL


def _check_low_brightness(frame: np.ndarray) -> bool:
    """
    Return True if the mean brightness of the frame is below LOW_BRIGHTNESS_THRESHOLD.
    """
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(grey)) < LOW_BRIGHTNESS_THRESHOLD


def _detect_trailing_car(back_frame: np.ndarray) -> bool:
    """
    Return True if a large vehicle is detected approaching from behind.
    """
    h, w  = back_frame.shape[:2]
    frame_area = h * w

    # Greyscale -> blur -> Canny
    grey    = cv2.cvtColor(back_frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(grey, (5, 5), 0)
    edges   = cv2.Canny(blurred, 50, 150)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    for contour in contours:
        area = cv2.contourArea(contour)
        cx, cy, cw, ch = cv2.boundingRect(contour)

        area_ok   = area >= frame_area * TRAILING_CAR_MIN_AREA_RATIO
        width_ok  = cw   >= w          * TRAILING_CAR_WIDTH_RATIO
        height_ok = ch   >= h          * 0.3

        if area_ok and width_ok and height_ok:
            return True

    return False
