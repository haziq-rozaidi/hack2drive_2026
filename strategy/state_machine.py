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

        Args:
            token_detections: Output of token_detector.detect_tokens().
            scene_state:      Output of scene_detector.detect_scene(), or None.

        Returns:
            (state, steering_target, accel_target)
            steering_target: float in [-1.0, 1.0]  (negative=left, positive=right)
            accel_target:    float in [-1.0, 1.0]  (positive=forward)
        """
        if scene_state is None:
            return (self.state, 0.0, 1.0)

        # --- Priority 1: timed lane change in progress ---
        if self.state in (DriveState.LANE_CHANGE_LEFT, DriveState.LANE_CHANGE_RIGHT):
            if self._time_in_state() < LANE_CHANGE_HOLD_TIME:
                steer = -1.0 if self.state == DriveState.LANE_CHANGE_LEFT else 1.0
                return (self.state, steer, 1.0)
            # Lane change complete — return to cruise
            self._transition(DriveState.CRUISE)

        # --- Priority 2: trailing car event ---
        if scene_state.get('trailing_car_detected'):
            self._transition(DriveState.LANE_CHANGE_LEFT)
            return (self.state, -1.0, 1.0)

        # --- Priority 3: avoid nearby red tokens ---
        red_tokens = [t for t in token_detections if t['type'] == 'red']
        if red_tokens:
            closest_red = max(red_tokens, key=lambda t: t['area'])
            cx, cy = closest_red['center']
            if cy > TOKEN_NEAR_Y:
                # Steer away from the red token's side
                if cx < LANE_CENTER_PIXEL:
                    self._transition(DriveState.LANE_CHANGE_RIGHT)
                    return (self.state, 1.0, 1.0)
                else:
                    self._transition(DriveState.LANE_CHANGE_LEFT)
                    return (self.state, -1.0, 1.0)

        # --- Priority 4: steer toward nearby green tokens ---
        green_tokens = [t for t in token_detections if t['type'] == 'green']
        if green_tokens:
            closest_green = max(green_tokens, key=lambda t: t['area'])
            cx, cy = closest_green['center']
            if cy > TOKEN_NEAR_Y:
                self._transition(DriveState.COLLECT_TOKEN)
                if cx < LANE_CENTER_PIXEL - TOKEN_CENTER_DEADBAND:
                    return (self.state, -0.5, 1.0)
                elif cx > LANE_CENTER_PIXEL + TOKEN_CENTER_DEADBAND:
                    return (self.state, 0.5, 1.0)
                return (self.state, 0.0, 1.0)

        # --- Default: cruise straight ---
        self._transition(DriveState.CRUISE)
        return (self.state, 0.0, 1.0)

    def force_lane_change(self, direction: str) -> None:
        """
        Externally trigger a lane change without going through update().
        Called by event_handler when an event overrides normal decision logic.

        Args:
            direction: 'left' or 'right'
        """
        if direction == 'left':
            self._transition(DriveState.LANE_CHANGE_LEFT)
        elif direction == 'right':
            self._transition(DriveState.LANE_CHANGE_RIGHT)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _transition(self, new_state: DriveState) -> None:
        """Transition to a new state and reset the state timer."""
        if self.state != new_state:
            self.state = new_state
            self._state_entry_time = time.time()

    def _time_in_state(self) -> float:
        """Seconds elapsed since the last state transition."""
        return time.time() - self._state_entry_time
