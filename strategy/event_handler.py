"""
RTSE event handler — maps dynamic simulator events to state machine transitions.

Owner: Member D

Public interface:
    handle_events(scene_state, state_machine) -> None

Called once per processing cycle before state_machine.update().
Add new event handlers here as new simulator events are introduced.
"""

from strategy.state_machine import DriveState, StateMachine


def handle_events(scene_state: dict | None, state_machine: StateMachine) -> None:
    """
    Inspect scene_state for active RTSE events and trigger appropriate state machine responses.

    Steps:
        1. Return immediately if scene_state is None.
        2. If scene_state['trailing_car_detected'] is True → call _handle_trailing_car.
        3. If scene_state['brightness_low'] is True → call _handle_low_brightness.

    Args:
        scene_state:   Output of scene_detector.detect_scene(), or None.
        state_machine: The shared StateMachine instance (may be mutated).
    """
    if scene_state is None:
        return

    if scene_state.get('trailing_car_detected', False):
        _handle_trailing_car(state_machine)

    if scene_state.get('brightness_low', False):
        _handle_low_brightness()


# ---------------------------------------------------------------------------
# Private event handlers — add new ones here as new simulator events are introduced
# ---------------------------------------------------------------------------

def _handle_trailing_car(state_machine: StateMachine) -> None:
    """
    Trigger a lane change when a trailing car is detected.

    Steps:
        1. If state_machine.state is NOT already LANE_CHANGE_LEFT or LANE_CHANGE_RIGHT,
           call state_machine.force_lane_change('left').
           (Do nothing if a lane change is already in progress.)
    """
    if state_machine.state not in (DriveState.LANE_CHANGE_LEFT, DriveState.LANE_CHANGE_RIGHT):
        state_machine.force_lane_change('left')


def _handle_low_brightness() -> None:
    """
    Respond to the Low Brightness event.

    Placeholder — extend when the simulator exposes a headlight control command.
    Currently a no-op; the state machine continues normally.
    """
    pass  # TODO: send headlight-on command via control channel when API is documented
