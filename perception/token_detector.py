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
        List of detection dicts sorted by area descending (largest = most relevant).
        Returns an empty list if frame is None or no tokens are detected.

    Each dict in the returned list:
        {
            'type':   'green' | 'red' | 'yellow',
            'center': (int, int),            # (x, y) pixel coordinates of bounding-rect centre
            'area':   float,                 # contour area in pixels²
            'bbox':   (int, int, int, int),  # (x, y, w, h) bounding rectangle
        }

    Steps:
        1. Return [] if frame is None.
        2. Convert frame to HSV with cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).
        3. Build masks with cv2.inRange using bounds from config.py:
             green  — single range  (GREEN_HSV_LOWER / GREEN_HSV_UPPER)
             red    — two ranges combined with cv2.bitwise_or
                       (RED_HSV_LOWER1/UPPER1 and RED_HSV_LOWER2/UPPER2)
             yellow — single range  (YELLOW_HSV_LOWER / YELLOW_HSV_UPPER)
        4. Call _extract_detections(mask, token_type) for each colour.
        5. Combine all results and sort by area descending before returning.
    """
    pass


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _extract_detections(mask: np.ndarray, token_type: str) -> list[dict]:
    """Find contours in a binary mask and return qualifying detection dicts.

    Steps:
        1. Call cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE).
        2. For each contour compute cv2.contourArea; skip if < MIN_TOKEN_AREA.
        3. Compute bounding rect with cv2.boundingRect; derive centre as (x + w//2, y + h//2).
        4. Append {'type': token_type, 'center': ..., 'area': ..., 'bbox': ...} to results.
        5. Return the results list.
    """
    pass
