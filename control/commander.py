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

        Steering tap behaviour:
        - When a non-zero steering_target arrives and no tap is active, start a new tap.
        - Hold the tap value for STEERING_TAP_DURATION seconds, then return to 0.0.
        - A new tap is ignored while a previous one is still active.

        Args:
            steering_target: Desired steering direction in [-1.0, 1.0].
            accel_target:    Desired acceleration in [-1.0, 1.0].

        Returns:
            (steering_input, acceleration_input) — ready to pack and send to simulator.
        """
        now = time.time()
        steering_out = self._compute_tap_steering(now, steering_target)
        acceleration_out = float(accel_target)
        return (steering_out, acceleration_out)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _compute_tap_steering(self, now: float, target: float) -> float:
        """Apply tap-steering logic and return the current steering output."""
        # Start a new tap only when no tap is currently active
        if target != 0.0 and self._tap_start is None:
            self._tap_start = now
            self._tap_value = float(target)

        if self._tap_start is not None:
            elapsed = now - self._tap_start
            if elapsed < STEERING_TAP_DURATION:
                return self._tap_value
            # Tap duration expired — return to centre
            self._tap_start = None
            self._tap_value = 0.0

        return 0.0
