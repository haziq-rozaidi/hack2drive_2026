"""
Commander — converts strategy targets into concrete control signals.

Owner: Member D

Implements tap steering as required by the game rules:
    Steer right:  steering = 0.0 → +1.0 (held for STEERING_TAP_DURATION) → 0.0
    Steer left:   steering = 0.0 → -1.0 (held for STEERING_TAP_DURATION) → 0.0

Emergency mode bypasses the tap delay and applies the steering value directly
for the current cycle. Used by EMERGENCY_LANE_CHANGE state.

Acceleration is clamped to [-1.0, 1.0] and passed through without modification.

Public interface:
    Commander.generate_controls(steering_target, accel_target, emergency) -> (float, float)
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
        emergency: bool = False,
    ) -> tuple[float, float]:
        """
        Translate steering and acceleration targets into output control values.

        Tap-steering behaviour (non-emergency):
            - When a non-zero steering_target arrives and no tap is active, start a new tap.
            - Hold the tap value for STEERING_TAP_DURATION seconds, then return to 0.0.
            - Ignore new steering requests while a tap is already active.

        Emergency mode:
            - Cancel any active tap and apply steering_target directly for this cycle.
            - Used by EMERGENCY_LANE_CHANGE to skip tap delay.

        Args:
            steering_target: Desired steering direction in [-1.0, 1.0].
            accel_target:    Desired acceleration in [-1.0, 1.0].
            emergency:       If True, bypass tap delay and output steering directly.

        Returns:
            (steering_input, acceleration_input) ready to pack and send to the simulator.
        """
        steering_target = max(-1.0, min(1.0, steering_target))
        accel_target = max(-1.0, min(1.0, accel_target))

        if emergency:
            # Bypass tap — cancel any active tap and output directly
            self._tap_start = None
            self._tap_value = 0.0
            return (steering_target, accel_target)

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
                return self._tap_value
            else:
                self._tap_start = None
                self._tap_value = 0.0

        # Step 3: No active tap
        return 0.0
