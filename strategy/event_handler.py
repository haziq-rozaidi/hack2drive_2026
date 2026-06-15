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
    The state machine emits accel=-1.0 for that one cycle and sets
    light_restored=True before transitioning back to CRUISE.
    """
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
        count == 1  →  force_lane_change('left')   (10 s deadline)
        count >= 2  →  force_state(EMERGENCY_LANE_CHANGE)  (3 s deadline)

    Falling-edge resets chasing_car_active so the next appearance is counted.
    """
    trailing_detected = scene_state.get('trailing_car_detected', False)

    if trailing_detected and not shared_data['chasing_car_active']:
        # Rising edge — new appearance
        shared_data['chasing_car_active'] = True
        shared_data['chasing_car_count'] += 1

        if shared_data['chasing_car_count'] == 1:
            sm.force_lane_change('left')
        elif shared_data['chasing_car_count'] >= 2:
            sm.force_state(DriveState.EMERGENCY_LANE_CHANGE)

    elif not trailing_detected and shared_data['chasing_car_active']:
        # Falling edge — car is gone; ready for next appearance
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

    if police_detected and not shared_data['police_active']:
        # First detection — open event window
        shared_data['police_active'] = True
        shared_data['police_start_time'] = time.time()

    if shared_data['police_active']:
        elapsed = time.time() - shared_data['police_start_time']
        if elapsed > POLICE_EVENT_DURATION:
            shared_data['police_active'] = False
        elif not shared_data['police_red_collected']:
            if sm.state != DriveState.POLICE_COLLECT_RED:
                sm.force_state(DriveState.POLICE_COLLECT_RED)
