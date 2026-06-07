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
        # ---- Priority 1: Timed lane change in progress ----
        if self.state in (DriveState.LANE_CHANGE_LEFT, DriveState.LANE_CHANGE_RIGHT):
            if self._time_in_state() < LANE_CHANGE_HOLD_TIME:
                # Hold lane change: return current direction
                steering = -1.0 if self.state == DriveState.LANE_CHANGE_LEFT else 1.0
                return (self.state, steering, 1.0)
            else:
                # Lane change hold time expired; transition back to CRUISE
                self._transition(DriveState.CRUISE)

        # ---- Priority 2: Trailing car event ----
        if scene_state is not None and scene_state.get('trailing_car_detected', False):
            self._transition(DriveState.LANE_CHANGE_LEFT)
            return (self.state, -1.0, 1.0)

        # ---- Priority 3: Nearby red token ----
        red_tokens = [
            t for t in token_detections
            if t.get('type') == 'red' and t.get('center', (0, 0))[1] > TOKEN_NEAR_Y
        ]
        if red_tokens:
            # Take largest red token
            red_token = max(red_tokens, key=lambda t: t.get('area', 0))
            token_x = red_token['center'][0]
            # Lane change away from token
            if token_x < LANE_CENTER_PIXEL:
                # Token on left; move right
                self._transition(DriveState.LANE_CHANGE_RIGHT)
                return (self.state, 1.0, 1.0)
            else:
                # Token on right; move left
                self._transition(DriveState.LANE_CHANGE_LEFT)
                return (self.state, -1.0, 1.0)

        # ---- Priority 4: Nearby green token ----
        green_tokens = [
            t for t in token_detections
            if t.get('type') == 'green' and t.get('center', (0, 0))[1] > TOKEN_NEAR_Y
        ]
        if green_tokens:
            # Take largest green token
            green_token = max(green_tokens, key=lambda t: t.get('area', 0))
            token_x = green_token['center'][0]
            self._transition(DriveState.COLLECT_TOKEN)

            # Steer toward token center with deadband
            left_bound = LANE_CENTER_PIXEL - TOKEN_CENTER_DEADBAND
            right_bound = LANE_CENTER_PIXEL + TOKEN_CENTER_DEADBAND

            if token_x < left_bound:
                steering = -0.5  # Steer left
            elif token_x > right_bound:
                steering = 0.5   # Steer right
            else:
                steering = 0.0   # Within deadband; no steering

            return (self.state, steering, 1.0)

        # ---- Priority 5: Default — cruise ----
        self._transition(DriveState.CRUISE)
        return (self.state, 0.0, 1.0)

    def force_lane_change(self, direction: str) -> None:
        """
        Externally trigger a lane change (called by event_handler).

        Args:
            direction: 'left'  → transition to LANE_CHANGE_LEFT
                       'right' → transition to LANE_CHANGE_RIGHT
        """
        if direction == 'left':
            self._transition(DriveState.LANE_CHANGE_LEFT)
        elif direction == 'right':
            self._transition(DriveState.LANE_CHANGE_RIGHT)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _transition(self, new_state: DriveState) -> None:
        """Transition to new_state and reset _state_entry_time. No-op if already in that state."""
        if self.state != new_state:
            self.state = new_state
            self._state_entry_time = time.time()

    def _time_in_state(self) -> float:
        """Return seconds elapsed since the last call to _transition."""
        return time.time() - self._state_entry_time
