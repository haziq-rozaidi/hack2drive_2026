"""
Commander — converts strategy targets into concrete control signals.

Owner: Member D

Implements tap steering as required by the game rules:
    Steer right:  steering = 0.0 → +1.0 (held for STEERING_TAP_DURATION) → 0.0
    Steer left:   steering = 0.0 → -1.0 (held for STEERING_TAP_DURATION) → 0.0

Acceleration is passed through directly without modification.

Public interface:
    Commander.generate_controls(steering_target, accel_target) -> (float, float)
"""

import time

from config import STEERING_TAP_DURATION


class Commander:
    """
    Stateful control signal generator with tap-steering support.

    Create a single instance and call generate_controls() once per control cycle.
    """

    def __init__(self) -> None:
        self._tap_start: float | None = None   # wall-clock time when the current tap began
        self._tap_value: float = 0.0           # steering value being held during this tap

    def generate_controls(
        self,
        steering_target: float,
        accel_target: float,
    ) -> tuple[float, float]:
        """
        Translate steering and acceleration targets into output control values.

        Tap-steering behaviour:
            - When a non-zero steering_target arrives and no tap is active, start a new tap.
            - Hold the tap value for STEERING_TAP_DURATION seconds, then return to 0.0.
            - Ignore new steering requests while a tap is already active.

        Acceleration:
            - Pass accel_target through directly as a float.

        Args:
            steering_target: Desired steering direction in [-1.0, 1.0].
            accel_target:    Desired acceleration in [-1.0, 1.0].

        Returns:
            (steering_input, acceleration_input) ready to pack and send to the simulator.
        """
        now = time.time()
        steering_input = self._compute_tap_steering(now, steering_target)
        return (steering_input, accel_target)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _compute_tap_steering(self, now: float, target: float) -> float:
        """
        Apply tap-steering timing logic and return the current steering output.

        Steps:
            1. If target != 0.0 and self._tap_start is None:
                   set self._tap_start = now, self._tap_value = target.
            2. If self._tap_start is not None:
                   if (now - self._tap_start) < STEERING_TAP_DURATION → return self._tap_value.
                   else reset self._tap_start = None, self._tap_value = 0.0.
            3. Return 0.0.
        """
        # Step 1: Start a new tap if target is non-zero and no tap is active
        if target != 0.0 and self._tap_start is None:
            self._tap_start = now
            self._tap_value = target

        # Step 2: Check if a tap is currently active
        if self._tap_start is not None:
            elapsed = now - self._tap_start
            if elapsed < STEERING_TAP_DURATION:
                # Tap is still within duration; hold the value
                return self._tap_value
            else:
                # Tap duration expired; reset
                self._tap_start = None
                self._tap_value = 0.0

        # Step 3: Return 0.0 (no active tap)
        return 0.0
