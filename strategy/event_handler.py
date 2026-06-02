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
    Inspect scene_state for active RTSE events and trigger appropriate responses.

    Args:
        scene_state:   Output of scene_detector.detect_scene(), or None.
        state_machine: The shared StateMachine instance (may be mutated).
    """
    if scene_state is None:
        return

    if scene_state.get('trailing_car_detected'):
        _handle_trailing_car(state_machine)

    if scene_state.get('brightness_low'):
        _handle_low_brightness()


# ---------------------------------------------------------------------------
# Private event handlers — add new ones here for Phase 1b / new challenges
# ---------------------------------------------------------------------------

def _handle_trailing_car(state_machine: StateMachine) -> None:
    """
    Switch lanes when a trailing car is detected.

    Prefers a left lane change. Does nothing if a lane change is already in
    progress so the current manoeuvre can complete uninterrupted.
    """
    if state_machine.state not in (DriveState.LANE_CHANGE_LEFT, DriveState.LANE_CHANGE_RIGHT):
        state_machine.force_lane_change('left')


def _handle_low_brightness() -> None:
    """
    Respond to the Low Brightness event.

    Placeholder — extend this function when the simulator exposes a headlight
    control command. Currently a no-op; the state machine continues normally.
    """
    pass  # TODO: send headlight-on command via control channel when API is documented
