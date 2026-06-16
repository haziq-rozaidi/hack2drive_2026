"""
Scene detector — estimates lane position and detects dynamic RTSE events.

Owner: Member C

Public interface:
    detect_scene(front_frame, back_frame) -> dict

Returned dict (all 5 keys always present):
    {
        'lane_center_offset':     float,  # pixels; negative = car left of frame centre
        'trailing_car_detected':  bool,   # large vehicle approaching from behind
        'trailing_car_proximity': float,  # proximity metric (0.0 to 1.0)
        'brightness_low':         bool,   # mean brightness below threshold
        'police_car_detected':    bool,   # police car detected ahead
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
    POLICE_CAR_MIN_AREA_RATIO,
    POLICE_CAR_HSV_BLUE_LOWER,
    POLICE_CAR_HSV_BLUE_UPPER,
)


def detect_scene(
    front_frame: np.ndarray | None,
    back_frame: np.ndarray | None,
) -> dict:
    """
    Analyse front and back camera frames to produce scene state.

    Returns a dict with ALL 5 keys always present.
    """
    # Safe defaults
    result = {
        'lane_center_offset':     0.0,
        'trailing_car_detected':  False,
        'trailing_car_proximity': 0.0,
        'brightness_low':         False,
        'police_car_detected':    False,
    }

    # Front camera analysis
    if front_frame is not None:
        result['lane_center_offset'] = _estimate_lane_offset(front_frame)
        result['brightness_low']     = _check_low_brightness(front_frame)
        result['police_car_detected'] = _detect_police_car(front_frame)

    # Back camera analysis
    if back_frame is not None:
        detected, proximity = _detect_trailing_car(back_frame)
        result['trailing_car_detected'] = detected
        result['trailing_car_proximity'] = proximity

    return result


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _estimate_lane_offset(frame: np.ndarray, lane_center_override: float = None) -> float:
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
    
    # Derive lane center dynamically unless overridden
    lane_center = lane_center_override if lane_center_override is not None else (w / 2.0)
    return road_centre - lane_center


def _check_low_brightness(frame: np.ndarray) -> bool:
    """
    Return True if the mean brightness of the frame is below LOW_BRIGHTNESS_THRESHOLD.
    """
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(grey)) < LOW_BRIGHTNESS_THRESHOLD


def _detect_trailing_car(back_frame: np.ndarray) -> tuple[bool, float]:
    """
    Detect a large vehicle approaching from behind.

    Returns:
        (detected: bool, proximity: float)
        proximity is the largest matching contour area normalized by total frame area.
    """
    h, w  = back_frame.shape[:2]
    frame_area = h * w
    if frame_area == 0:
        return False, 0.0

    # Greyscale -> blur -> Canny
    grey    = cv2.cvtColor(back_frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(grey, (5, 5), 0)
    edges   = cv2.Canny(blurred, 50, 150)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    detected = False
    max_area = 0.0

    for contour in contours:
        area = cv2.contourArea(contour)
        cx, cy, cw, ch = cv2.boundingRect(contour)

        area_ok   = area >= frame_area * TRAILING_CAR_MIN_AREA_RATIO
        width_ok  = cw   >= w          * TRAILING_CAR_WIDTH_RATIO
        height_ok = ch   >= h          * 0.3 # height ratio check

        if area_ok and width_ok and height_ok:
            detected = True
            if area > max_area:
                max_area = area

    proximity = max_area / frame_area if frame_area > 0 else 0.0
    return detected, proximity


def _detect_police_car(front_frame: np.ndarray) -> bool:
    """
    Detect police emergency lights in the upper half of the front frame.
    """
    if front_frame is None:
        return False

    h, w = front_frame.shape[:2]
    frame_area = h * w
    if frame_area == 0:
        return False

    # Step 1: Crop upper 50% of front_frame (where approaching police lights appear)
    upper_half = front_frame[0:int(h * 0.5), :]

    # Step 2: HSV mask using police emergency blue bounds from config
    hsv = cv2.cvtColor(upper_half, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array(POLICE_CAR_HSV_BLUE_LOWER, dtype=np.uint8),
        np.array(POLICE_CAR_HSV_BLUE_UPPER, dtype=np.uint8),
    )

    # Step 3: Find contours; return True if any contour area exceeds threshold
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        area = cv2.contourArea(contour)
        if area >= POLICE_CAR_MIN_AREA_RATIO * frame_area:
            return True

    return False
