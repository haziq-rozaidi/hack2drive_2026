"""
Drive state machine — core decision-making for lane management and token interactions.

Owner: Member D

Public interface:
    DriveState    — Enum of possible driving states
    StateMachine  — stateful class; call update() each processing cycle

update() consumes perception outputs and returns (state, steering_target, accel_target).
Tune decision thresholds in config.py.
"""

import time
from enum import Enum, auto

from config import (
    LANE_CHANGE_HOLD_TIME,
    TOKEN_NEAR_Y,
    TOKEN_CENTER_DEADBAND,
    LANE_CENTER_PIXEL,
)


class DriveState(Enum):
    CRUISE = auto()
    LANE_CHANGE_LEFT = auto()
    LANE_CHANGE_RIGHT = auto()
    COLLECT_TOKEN = auto()
    AVOID_TOKEN = auto()
    RESPOND_EVENT = auto()


class StateMachine:
    """
    Finite state machine that maps perception inputs to steering and acceleration targets.

    Priority order (highest first):
        1. Timed lane change in progress — hold until LANE_CHANGE_HOLD_TIME expires
        2. Trailing car event           — lane change left
        3. Nearby red token             — lane change away from token
        4. Nearby green token           — steer toward token centre
        5. Default                      — cruise straight at full acceleration
    """

    def __init__(self) -> None:
        self.state: DriveState = DriveState.CRUISE
        self._state_entry_time: float = time.time()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update(
        self,
        token_detections: list[dict],
        scene_state: dict | None,
    ) -> tuple[DriveState, float, float]:
        """
        Compute the next drive state and control targets.

        Returns (state, steering_target, accel_target).
            steering_target: float in [-1.0, 1.0]  (negative=left, positive=right)
            accel_target:    float in [-1.0, 1.0]  (positive=forward)

        Priority order (highest first):
            1. Timed lane change in progress:
                   If self.state is LANE_CHANGE_LEFT or LANE_CHANGE_RIGHT AND
                   _time_in_state() < LANE_CHANGE_HOLD_TIME, hold the steering and return.
                   Otherwise transition back to CRUISE.
            2. Trailing car (scene_state['trailing_car_detected'] is True):
                   Transition to LANE_CHANGE_LEFT, return steer=-1.0, accel=1.0.
            3. Nearby red token (type=='red' and center_y > TOKEN_NEAR_Y):
                   Take the red token with the largest area.
                   If center_x < LANE_CENTER_PIXEL → LANE_CHANGE_RIGHT (steer=+1.0).
                   Else → LANE_CHANGE_LEFT (steer=-1.0). accel=1.0.
            4. Nearby green token (type=='green' and center_y > TOKEN_NEAR_Y):
                   Take the green token with the largest area.
                   If center_x < LANE_CENTER_PIXEL - TOKEN_CENTER_DEADBAND → steer=-0.5.
                   If center_x > LANE_CENTER_PIXEL + TOKEN_CENTER_DEADBAND → steer=+0.5.
                   Otherwise steer=0.0. Transition to COLLECT_TOKEN. accel=1.0.
            5. Default: transition to CRUISE, return steer=0.0, accel=1.0.

        Args:
            token_detections: Output of token_detector.detect_tokens().
            scene_state:      Output of scene_detector.detect_scene(), or None.
        """
        pass

    def force_lane_change(self, direction: str) -> None:
        """
        Externally trigger a lane change (called by event_handler).

        Args:
            direction: 'left'  → transition to LANE_CHANGE_LEFT
                       'right' → transition to LANE_CHANGE_RIGHT
        """
        pass

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _transition(self, new_state: DriveState) -> None:
        """Transition to new_state and reset _state_entry_time. No-op if already in that state."""
        pass

    def _time_in_state(self) -> float:
        """Return seconds elapsed since the last call to _transition."""
        pass
