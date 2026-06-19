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
    LANE_CHANGE_HOLD_TIME_EMERGENCY,
    TOKEN_NEAR_Y,
    TOKEN_CENTER_DEADBAND,
    LANE_CENTER_PIXEL,
)


class DriveState(Enum):
    CRUISE                = auto()
    LANE_CHANGE_LEFT      = auto()
    LANE_CHANGE_RIGHT     = auto()
    COLLECT_TOKEN         = auto()
    AVOID_TOKEN           = auto()
    RESPOND_EVENT         = auto()
    LOW_LIGHT_RESPONSE    = auto()   # emit acc=-1.0 once to restore light
    EMERGENCY_LANE_CHANGE = auto()   # hard lane change right, no tap delay
    POLICE_COLLECT_RED    = auto()   # steer toward priority red token
    GOLDEN_LANE_NAVIGATE  = auto()   # steer toward golden lane; hold until arrived


class StateMachine:
    """
    Finite state machine that maps perception inputs to steering and acceleration targets.

    Priority order (highest first):
        1. LOW_LIGHT_RESPONSE active            — emit accel=-1.0 once, set light_restored, → CRUISE
        2. Timed lane-change / emergency        — hold steering until hold time expires
        3. Golden lane active, not yet passed   — GOLDEN_LANE_NAVIGATE: steer toward target lane
        4. Police active, red not collected     — steer toward priority=True red token
        5. [Chasing car]                        — forced by event_handler; held by priority 2
        6. Nearby red token (not police)        — AVOID_TOKEN: lane change away
        7. Nearby green token                   — COLLECT_TOKEN: steer toward centre (prefers golden lane)
        8. Default                              — CRUISE, steer=0.0, accel=1.0
    """

    def __init__(self) -> None:
        self.state: DriveState = DriveState.CRUISE
        self._state_entry_time: float = time.time()
        self._avoid_steer: float = 0.0      # held steering direction for AVOID_TOKEN
        self._emergency_steer: float = 1.0  # held emergency evasion steering direction
        self._had_priority_token: bool = False  # track priority token disappearance

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update(
        self,
        token_detections: list[dict],
        scene_state: dict | None,
        shared_data: dict,
    ) -> tuple[DriveState, float, float]:
        """
        Compute the next drive state and control targets.

        Returns (state, steering_target, accel_target).
            steering_target: float in [-1.0, 1.0]  (negative=left, positive=right)
            accel_target:    float in [-1.0, 1.0]  (positive=forward)

        Args:
            token_detections: Output of token_detector.detect_tokens() (includes 'priority' field).
            scene_state:      Output of scene_detector.detect_scene(), or None.
            shared_data:      Phase 2/3 event state snapshot; LOW_LIGHT_RESPONSE writes
                              light_restored; GOLDEN_LANE_NAVIGATE reads golden_lane_active/
                              golden_lane_number/golden_lane_passed.
        """
        current_lane = scene_state.get('current_lane', 2) if scene_state else 2

        # ---- Priority 1: LOW_LIGHT_RESPONSE — one-shot light restore ----
        if self.state == DriveState.LOW_LIGHT_RESPONSE:
            is_brightness_restored = (scene_state is not None and not scene_state.get('brightness_low', True))
            timeout = self._time_in_state() > 0.5

            if is_brightness_restored or timeout:
                shared_data['light_restored'] = True
                shared_data['low_light_active'] = False
                self._transition(DriveState.CRUISE)
                return (DriveState.CRUISE, 0.0, 1.0)
            else:
                return (DriveState.LOW_LIGHT_RESPONSE, 0.0, -1.0)

        # ---- Priority 2: Timed lane change / avoid / emergency in progress ----
        if self.state in (
            DriveState.LANE_CHANGE_LEFT,
            DriveState.LANE_CHANGE_RIGHT,
            DriveState.AVOID_TOKEN,
        ):
            if self._time_in_state() < LANE_CHANGE_HOLD_TIME:
                if self.state == DriveState.LANE_CHANGE_LEFT:
                    return (self.state, -1.0, 1.0)
                elif self.state == DriveState.LANE_CHANGE_RIGHT:
                    return (self.state, 1.0, 1.0)
                else:
                    return (self.state, self._avoid_steer, 1.0)
            else:
                self._transition(DriveState.CRUISE)

        if self.state == DriveState.EMERGENCY_LANE_CHANGE:
            if self._time_in_state() < LANE_CHANGE_HOLD_TIME_EMERGENCY:
                return (self.state, self._emergency_steer, 1.0)
            else:
                self._transition(DriveState.CRUISE)

        # ---- Priority 3: Golden lane active — navigate to target lane ----
        if shared_data.get('golden_lane_active') and not shared_data.get('golden_lane_passed'):
            target_lane = shared_data.get('golden_lane_number')
            if target_lane is not None and target_lane != current_lane:
                direction = -1.0 if target_lane < current_lane else 1.0
                self._transition(DriveState.GOLDEN_LANE_NAVIGATE)
                return (DriveState.GOLDEN_LANE_NAVIGATE, direction, 1.0)
            else:
                # Already on target lane — cruise in position
                self._transition(DriveState.CRUISE)
                return (DriveState.CRUISE, 0.0, 1.0)

        # ---- Priority 4: Police active — collect priority red token ----
        if shared_data.get('police_active') and not shared_data.get('police_red_collected'):
            self._transition(DriveState.POLICE_COLLECT_RED)
            priority_tokens = [
                t for t in token_detections
                if t.get('priority') and t.get('type') == 'red'
            ]
            if priority_tokens:
                self._had_priority_token = True
                best = max(priority_tokens, key=lambda t: t.get('area', 0))
                token_x, token_y = best['center']
                
                # Check if we ran over the priority red token (bottom of the screen)
                if token_y > 350:
                    shared_data['police_red_collected'] = True
                    self._had_priority_token = False
                    self._transition(DriveState.CRUISE)
                    return (self.state, 0.0, 1.0)

                # Decisive steering toward priority red token
                if token_x < LANE_CENTER_PIXEL - TOKEN_CENTER_DEADBAND:
                    steer = -1.0
                elif token_x > LANE_CENTER_PIXEL + TOKEN_CENTER_DEADBAND:
                    steer = 1.0
                else:
                    steer = 0.0
                return (self.state, steer, 1.0)
            else:
                return (self.state, 0.0, 1.0)
        else:
            self._had_priority_token = False

        # ---- Priority 6: Nearby red token (suppressed during police event) ----
        if not shared_data.get('police_active'):
            red_tokens = [
                t for t in token_detections
                if t.get('type') == 'red' and t.get('center', (0, 0))[1] > TOKEN_NEAR_Y
            ]
            if red_tokens:
                red_token = max(red_tokens, key=lambda t: t.get('area', 0))
                token_x = red_token['center'][0]
                if token_x < LANE_CENTER_PIXEL:
                    self._avoid_steer = 1.0
                else:
                    self._avoid_steer = -1.0
                self._transition(DriveState.AVOID_TOKEN)
                return (self.state, self._avoid_steer, 1.0)

        # ---- Priority 7: Nearby green token (prefers tokens in the golden lane) ----
        green_tokens = [
            t for t in token_detections
            if t.get('type') == 'green' and t.get('center', (0, 0))[1] > TOKEN_NEAR_Y
        ]
        if green_tokens:
            golden_greens = [t for t in green_tokens if t.get('in_golden_lane')]
            target_greens = golden_greens if golden_greens else green_tokens
            green_token = max(target_greens, key=lambda t: t.get('area', 0))
            token_x = green_token['center'][0]
            self._transition(DriveState.COLLECT_TOKEN)

            if token_x < LANE_CENTER_PIXEL - TOKEN_CENTER_DEADBAND:
                steering = -0.5
            elif token_x > LANE_CENTER_PIXEL + TOKEN_CENTER_DEADBAND:
                steering = 0.5
            else:
                steering = 0.0

            return (self.state, steering, 1.0)

        # ---- Priority 8: Default — cruise straight ----
        self._transition(DriveState.CRUISE)
        return (self.state, 0.0, 1.0)

    def force_lane_change(self, direction: str) -> None:
        """
        Externally trigger a lane change (called by event_handler).

        Args:
            direction: 'left'  → LANE_CHANGE_LEFT
                       'right' → LANE_CHANGE_RIGHT
        """
        if direction == 'left':
            self._transition(DriveState.LANE_CHANGE_LEFT)
        elif direction == 'right':
            self._transition(DriveState.LANE_CHANGE_RIGHT)

    def force_state(self, new_state: DriveState, direction: str = None) -> None:
        """
        Externally force the machine into a specific state (called by event_handler).

        Args:
            new_state: DriveState to transition to immediately.
            direction: Optional direction parameter for EMERGENCY_LANE_CHANGE state.
        """
        if new_state == DriveState.EMERGENCY_LANE_CHANGE:
            if direction == 'left':
                self._emergency_steer = -1.0
            else:
                self._emergency_steer = 1.0
        self._transition(new_state)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _transition(self, new_state: DriveState) -> None:
        if self.state != new_state:
            print(f"[StateMachine] State transition: {self.state.name} -> {new_state.name}")
            self.state = new_state
            self._state_entry_time = time.time()

    def _time_in_state(self) -> float:
        return time.time() - self._state_entry_time
