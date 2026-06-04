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

    Returns a dict with ALL of the following keys always present:
        {
            'lane_center_offset':    float,  # pixels; negative=car left, positive=car right
            'trailing_car_detected': bool,
            'brightness_low':        bool,
        }

    Steps:
        1. Initialise result with default values (0.0, False, False).
        2. If front_frame is not None:
               result['lane_center_offset'] = _estimate_lane_offset(front_frame)
               result['brightness_low']     = _check_low_brightness(front_frame)
        3. If back_frame is not None:
               result['trailing_car_detected'] = _detect_trailing_car(back_frame)
        4. Return result.

    Args:
        front_frame: BGR frame from the front camera (or None if not yet available).
        back_frame:  BGR frame from the back camera (or None if not yet available).
    """
    pass


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _estimate_lane_offset(frame: np.ndarray) -> float:
    """
    Estimate the car's horizontal offset from the road centre in pixels.

    Positive value → detected road centre is right of frame centre (car drifts left).
    Negative value → detected road centre is left of frame centre (car drifts right).

    Suggested approach:
        1. Crop the bottom ~35% of the frame (road markings are most visible there).
        2. Convert ROI to greyscale → GaussianBlur → Canny edge detection.
        3. Sum edge pixel values per column (np.sum along axis=0).
        4. Find columns whose sum exceeds 30% of the maximum column sum.
        5. offset = mean(lane_cols) - LANE_CENTER_PIXEL
        6. Return 0.0 if no edge columns are found.
    """
    pass


def _check_low_brightness(frame: np.ndarray) -> bool:
    """
    Return True if the mean brightness of the frame is below LOW_BRIGHTNESS_THRESHOLD.

    Suggested approach:
        Convert frame to greyscale; compute np.mean; compare to LOW_BRIGHTNESS_THRESHOLD.
    """
    pass


def _detect_trailing_car(back_frame: np.ndarray) -> bool:
    """
    Return True if a large vehicle is detected approaching from behind.

    Suggested approach:
        1. Convert back_frame to greyscale → GaussianBlur → Canny edges.
        2. Find contours; compute bounding rect for each.
        3. Return True if any contour satisfies all three conditions:
               area  >= frame_area * TRAILING_CAR_MIN_AREA_RATIO
               width >= frame_width * TRAILING_CAR_WIDTH_RATIO
               height >= frame_height * 0.3
        4. Return False if no such contour exists.
    """
    pass
