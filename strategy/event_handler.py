"""
RTSE event handler — maps dynamic simulator events to state machine transitions.

Owner: Member D

Public interface:
    handle_events(scene_state, shared_data, state_machine) -> None

Called once per processing cycle before state_machine.update().
All three Phase 2 challenges plus the Phase 3 Golden Lane event are
handled here via private helpers.
"""

import time

from config import POLICE_EVENT_DURATION, GOLDEN_LANE_DURATION
from strategy.state_machine import DriveState, StateMachine


def handle_events(
    scene_state: dict | None,
    shared_data: dict,
    state_machine: StateMachine,
) -> None:
    """
    Inspect scene_state and shared_data for active RTSE events and trigger
    appropriate state machine responses.

    Calls the chasing-car, police, and golden-lane helpers unconditionally
    so that falling-edge detection and timeout checks run every cycle.

    Args:
        scene_state:   Output of scene_detector.detect_scene(), or None.
        shared_data:   Phase 2/3 event state — read/write.
        state_machine: The shared StateMachine instance (may be mutated).
    """
    if scene_state is None:
        return

    # Phase 3: set darkness_passed once light_restored becomes True (checked every cycle
    # so it fires even though brightness_low may already be False at that point)
    if shared_data.get('light_restored', False) and not shared_data.get('darkness_passed', False):
        shared_data['darkness_passed'] = True
        print("[EventHandler] [DARKNESS EVENT PASSED]")

    if scene_state.get('brightness_low', False):
        _handle_low_brightness(shared_data, state_machine)

    _handle_chasing_car(scene_state, shared_data, state_machine)
    _handle_police_car(scene_state, shared_data, state_machine)
    _handle_golden_lane(scene_state, shared_data, state_machine)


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

    Phase 3: sets chasing_car_a_passed / chasing_car_b_passed immediately
    once the corresponding transition is forced (the simulator gives no
    success signal, so forcing the response is the proxy for "passed").
    Also escalates straight to EMERGENCY_LANE_CHANGE when the trailing car
    is very close (trailing_car_proximity > 0.20), regardless of count.

    Falling-edge resets chasing_car_active so the next appearance is counted.
    """
    trailing_detected = scene_state.get('trailing_car_detected', False)
    proximity = scene_state.get('trailing_car_proximity', 0.0)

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
            shared_data['chasing_car_a_passed'] = True
            print("[EventHandler] [CHASING CAR A EVENT PASSED]")
        elif shared_data.get('chasing_car_count', 0) >= 2:
            sm.force_state(DriveState.EMERGENCY_LANE_CHANGE, direction)
            shared_data['chasing_car_b_passed'] = True
            print("[EventHandler] [CHASING CAR B EVENT PASSED]")

    elif not trailing_detected and shared_data.get('chasing_car_active', False):
        # Falling edge — car is gone; ready for next appearance
        print("[EventHandler] Chasing car is gone.")
        shared_data['chasing_car_active'] = False

    # Proximity-based escalation: if the trailing car is very close, escalate to
    # EMERGENCY_LANE_CHANGE immediately regardless of chasing_car_count.
    if trailing_detected and proximity > 0.20 and sm.state != DriveState.EMERGENCY_LANE_CHANGE:
        lane_offset = scene_state.get('lane_center_offset', 0.0)
        if lane_offset > 80:
            emerg_dir = 'right'
        elif lane_offset < -80:
            emerg_dir = 'left'
        else:
            emerg_dir = 'right'
        sm.force_state(DriveState.EMERGENCY_LANE_CHANGE, emerg_dir)
        shared_data['chasing_car_b_passed'] = True
        print(f"[EventHandler] Proximity escalation! proximity={proximity:.2f}, emergency {emerg_dir}")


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

    Phase 3: sets police_passed=True once police_red_collected becomes True
    (checked unconditionally every cycle, independent of the window state).
    """
    if shared_data.get('police_red_collected') and not shared_data.get('police_passed'):
        shared_data['police_passed'] = True
        print("[POLICE EVENT PASSED]")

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


def _handle_golden_lane(
    scene_state: dict,
    shared_data: dict,
    sm: StateMachine,
) -> None:
    """
    Phase 3 — Golden Lane event.

    On first visual detection of the Golden Lane HUD flash, opens a
    GOLDEN_LANE_DURATION-second window and records the target lane number.
    The state machine (Priority 3 in update()) handles steering toward the
    target lane while the window is open.
    At window expiry, sets golden_lane_passed=True if the car is on the
    target lane; closes the window regardless.
    """
    golden_detected = scene_state.get('golden_lane_detected', False)
    golden_active   = shared_data.get('golden_lane_active', False)

    # Opening the window: first detection while not already active
    if golden_detected and not golden_active:
        lane_num = scene_state.get('golden_lane_number')
        print(f"[EventHandler] Golden Lane event! Target lane: {lane_num}")
        shared_data['golden_lane_active']     = True
        shared_data['golden_lane_number']     = lane_num
        shared_data['golden_lane_start_time'] = time.time()
        sm.force_state(DriveState.GOLDEN_LANE_NAVIGATE)

    # Window expiry check
    if golden_active:
        elapsed = time.time() - shared_data.get('golden_lane_start_time', time.time())
        if elapsed >= GOLDEN_LANE_DURATION:
            current_lane = scene_state.get('current_lane', 2)
            target_lane  = shared_data.get('golden_lane_number')
            if current_lane == target_lane:
                shared_data['golden_lane_passed'] = True
                print("[EventHandler] [GOLDEN LANE EVENT PASSED]")
            else:
                print(
                    f"[EventHandler] [GOLDEN LANE EVENT FAILED] "
                    f"on lane {current_lane}, target was {target_lane}"
                )
            shared_data['golden_lane_active'] = False
