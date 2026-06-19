"""
RTSE event handler — maps dynamic simulator events to state machine transitions.

Owner: Member D

Public interface:
    handle_events(scene_state, shared_data, state_machine) -> None

Called once per processing cycle before state_machine.update().
All three Phase 2 challenges are handled here via private helpers.
"""

import time

from config import POLICE_EVENT_DURATION
from strategy.state_machine import DriveState, StateMachine


def handle_events(
    scene_state: dict | None,
    shared_data: dict,
    state_machine: StateMachine,
) -> None:
    """
    Inspect scene_state and shared_data for active RTSE events and trigger
    appropriate state machine responses.

    Calls all three challenge helpers unconditionally so that falling-edge
    detection and timeout checks run every cycle.

    Args:
        scene_state:   Output of scene_detector.detect_scene(), or None.
        shared_data:   Phase 2 event state — read/write.
        state_machine: The shared StateMachine instance (may be mutated).
    """
    if scene_state is None:
        return

    if scene_state.get('brightness_low', False):
        _handle_low_brightness(shared_data, state_machine)

    _handle_chasing_car(scene_state, shared_data, state_machine)
    _handle_police_car(scene_state, shared_data, state_machine)


# ---------------------------------------------------------------------------
# Private event handlers
# ---------------------------------------------------------------------------

def _handle_low_brightness(shared_data: dict, sm: StateMachine) -> None:
    """
    Challenge 1 — Low Light.

    Sets low_light_active=True. Forces LOW_LIGHT_RESPONSE once unless the
    light has already been restored (light_restored one-shot guard).
    The state machine emits acc=-1.0 until the light is restored or timeout.
    """
    # Guard against startup dark frames before the game starts
    game_start = shared_data.get('game_start_time')
    if game_start is not None:
        if time.time() - game_start < 2.0:
            return

    if not shared_data.get('low_light_active', False):
        print(f"[EventHandler] Low brightness detected! Starting low light response.")
    shared_data['low_light_active'] = True
    if not shared_data['light_restored']:
        sm.force_state(DriveState.LOW_LIGHT_RESPONSE)


def _handle_chasing_car(
    scene_state: dict,
    shared_data: dict,
    sm: StateMachine,
) -> None:
    """
    Challenge 2 — Chasing Car.

    Rising-edge detection increments chasing_car_count once per appearance
    and forces the appropriate lane-change response:
        count == 1  →  force_lane_change(direction)   (10 s deadline)
        count >= 2  →  force_state(EMERGENCY_LANE_CHANGE, direction)  (3 s deadline)

    Falling-edge resets chasing_car_active so the next appearance is counted.
    """
    trailing_detected = scene_state.get('trailing_car_detected', False)

    if trailing_detected and not shared_data.get('chasing_car_active', False):
        # Rising edge — new appearance
        shared_data['chasing_car_active'] = True
        shared_data['chasing_car_count'] = shared_data.get('chasing_car_count', 0) + 1

        lane_offset = scene_state.get('lane_center_offset', 0.0)
        
        # Decide direction based on current lane
        if lane_offset > 80:
            # We are in the left lane; must steer right to avoid
            direction = 'right'
        elif lane_offset < -80:
            # We are in the right lane; must steer left to avoid
            direction = 'left'
        else:
            # We are in the center lane; pick based on occurrence
            if shared_data.get('chasing_car_count', 0) == 1:
                direction = 'left'
            else:
                direction = 'right'

        print(f"[EventHandler] Chasing car detected! Count={shared_data['chasing_car_count']}, Lane Offset={lane_offset:.1f}, Evasion Direction={direction}")

        if shared_data.get('chasing_car_count', 0) == 1:
            sm.force_lane_change(direction)
        elif shared_data.get('chasing_car_count', 0) >= 2:
            sm.force_state(DriveState.EMERGENCY_LANE_CHANGE, direction)

    elif not trailing_detected and shared_data.get('chasing_car_active', False):
        # Falling edge — car is gone; ready for next appearance
        print("[EventHandler] Chasing car is gone.")
        shared_data['chasing_car_active'] = False


def _handle_police_car(
    scene_state: dict,
    shared_data: dict,
    sm: StateMachine,
) -> None:
    """
    Challenge 3 — Police Car.

    On first visual detection, opens a POLICE_EVENT_DURATION-second window.
    While the window is open and the red token has not been collected, forces
    POLICE_COLLECT_RED state so the state machine steers toward priority tokens.
    Closes the window (police_active=False) when the duration expires.
    """
    police_detected = scene_state.get('police_car_detected', False)

    if police_detected and not shared_data.get('police_active', False):
        # First detection — open event window
        print("[EventHandler] Police car detected! Opening 10s collection window.")
        shared_data['police_active'] = True
        shared_data['police_start_time'] = time.time()

    if shared_data.get('police_active', False):
        elapsed = time.time() - shared_data.get('police_start_time', time.time())
        if elapsed > POLICE_EVENT_DURATION:
            print("[EventHandler] Police car window expired.")
            shared_data['police_active'] = False
        elif not shared_data.get('police_red_collected', False):
            # Do not interrupt active lane changes, avoid maneuvers, or emergency evasions
            if sm.state not in (
                DriveState.LANE_CHANGE_LEFT,
                DriveState.LANE_CHANGE_RIGHT,
                DriveState.EMERGENCY_LANE_CHANGE,
                DriveState.AVOID_TOKEN,
                DriveState.LOW_LIGHT_RESPONSE,
            ):
                if sm.state != DriveState.POLICE_COLLECT_RED:
                    sm.force_state(DriveState.POLICE_COLLECT_RED)
