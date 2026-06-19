"""
Scene detector — estimates lane position and detects dynamic RTSE events.

Owner: Member C

Public interface:
    detect_scene(front_frame, back_frame) -> dict

Returned dict (all 8 keys always present):
    {
        'lane_center_offset':     float,  # pixels; negative = car left of frame centre
        'trailing_car_detected':  bool,   # large vehicle approaching from behind
        'trailing_car_proximity': float,  # proximity metric (0.0 to 1.0)
        'brightness_low':         bool,   # mean brightness below threshold
        'police_car_detected':    bool,   # police car detected ahead
        'golden_lane_detected':   bool,   # Golden Lane HUD flash detected
        'golden_lane_number':     int | None,  # target lane (1–3) or None
        'current_lane':           int,    # estimated current lane (1–3)
    }

Tune threshold constants in config.py against live simulator footage.
"""

import cv2
import numpy as np
from collections import deque

from config import (
    LOW_BRIGHTNESS_THRESHOLD,
    LANE_CENTER_PIXEL,
    TRAILING_CAR_MIN_AREA_RATIO,
    TRAILING_CAR_WIDTH_RATIO,
    POLICE_CAR_MIN_AREA_RATIO,
    POLICE_CAR_HSV_BLUE_LOWER,
    POLICE_CAR_HSV_BLUE_UPPER,
    GREEN_HSV_LOWER,
    GREEN_HSV_UPPER,
    NUM_LANES,
    LANE_BOUNDARY_FRACTIONS,
    GOLDEN_LANE_HUD_SPIKE_THRESHOLD,
    GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD,
)

# Rolling baseline deque of the last 10 HUD brightness values for Golden Lane detection
_hud_brightness_history = deque(maxlen=10)


def detect_scene(
    front_frame: np.ndarray | None,
    back_frame: np.ndarray | None,
) -> dict:
    """
    Analyse front and back camera frames to produce scene state.

    Returns a dict with ALL 8 keys always present.
    """
    # Ensure standard 640x480 resolution for resolution-independent calculation
    if front_frame is not None and (front_frame.shape[1] != 640 or front_frame.shape[0] != 480):
        front_frame = cv2.resize(front_frame, (640, 480))
    if back_frame is not None and (back_frame.shape[1] != 640 or back_frame.shape[0] != 480):
        back_frame = cv2.resize(back_frame, (640, 480))

    # Safe defaults
    result = {
        'lane_center_offset':     0.0,
        'trailing_car_detected':  False,
        'trailing_car_proximity': 0.0,
        'brightness_low':         False,
        'police_car_detected':    False,
        'golden_lane_detected':   False,
        'golden_lane_number':     None,
        'current_lane':           2,
    }

    # Front camera analysis
    if front_frame is not None:
        offset = _estimate_lane_offset(front_frame)
        result['lane_center_offset']   = offset
        result['current_lane']         = _estimate_current_lane(offset, front_frame.shape[1])
        result['brightness_low']       = _check_low_brightness(front_frame)
        result['police_car_detected']  = _detect_police_car(front_frame)
        
        detected, lane_num             = _detect_golden_lane_event(front_frame)
        result['golden_lane_detected'] = detected
        result['golden_lane_number']   = lane_num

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
    upper_area = upper_half.shape[0] * upper_half.shape[1]
    for contour in contours:
        area = cv2.contourArea(contour)
        if area >= POLICE_CAR_MIN_AREA_RATIO * upper_area:
            return True

    return False


def _detect_golden_lane_event(front_frame: np.ndarray) -> tuple[bool, int | None]:
    """
    Detect Golden Lane HUD brightness spike and identify the golden lane number.
    
    Returns:
        (detected: bool, lane_number: int | None)
    """
    global _hud_brightness_history
    if front_frame is None:
        return False, None

    h, w = front_frame.shape[:2]
    
    # Stage 1: Event trigger detection (HUD flash)
    # Crop the top 15% of front_frame (HUD / text area)
    hud_crop = front_frame[0:int(h * 0.15), :]
    mean_brightness = float(np.mean(cv2.cvtColor(hud_crop, cv2.COLOR_BGR2GRAY)))

    # Calculate rolling baseline mean
    if len(_hud_brightness_history) > 0:
        baseline_mean = sum(_hud_brightness_history) / len(_hud_brightness_history)
    else:
        baseline_mean = mean_brightness

    # Check for HUD flash spike
    is_spike = mean_brightness > baseline_mean + GOLDEN_LANE_HUD_SPIKE_THRESHOLD

    # Append to rolling baseline history only if it's NOT a spike to prevent baseline drift
    if not is_spike:
        _hud_brightness_history.append(mean_brightness)

    if not is_spike:
        return False, None

    # Stage 2: Lane number identification (token density)
    hsv = cv2.cvtColor(front_frame, cv2.COLOR_BGR2HSV)
    green_mask = cv2.inRange(
        hsv,
        np.array(GREEN_HSV_LOWER, dtype=np.uint8),
        np.array(GREEN_HSV_UPPER, dtype=np.uint8),
    )

    lane_counts = []
    for i in range(NUM_LANES):
        x_start = int(LANE_BOUNDARY_FRACTIONS[i] * w)
        x_end = int(LANE_BOUNDARY_FRACTIONS[i+1] * w)
        lane_crop = green_mask[:, x_start:x_end]
        count = int(np.sum(lane_crop > 0))
        lane_counts.append((count, i + 1))

    max_count, best_lane = max(lane_counts, key=lambda x: x[0])
    if max_count >= GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD:
        return True, best_lane

    return False, None


def _estimate_current_lane(lane_center_offset: float, frame_width: float) -> int:
    """
    Estimate which lane (1-3) the car is currently on.
    """
    car_x = (frame_width / 2.0) + lane_center_offset
    if car_x < frame_width * LANE_BOUNDARY_FRACTIONS[1]:
        return 1
    elif car_x < frame_width * LANE_BOUNDARY_FRACTIONS[2]:
        return 2
    else:
        return 3

