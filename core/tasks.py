"""
RTTask execute_func wrappers — the glue between the RTOS framework and domain modules.

Owner: Member A (integration)

Each function is called periodically by an RTTask thread (see main.py).
All shared_data reads and writes are protected by data_lock — no module
outside this file should touch shared_data directly.

Pipeline per processing cycle:
    Camera tasks  →  shared_data frames
    processing_task:
        read frames → detect_tokens + detect_scene → handle_events → state_machine.update
        → commander.generate_controls → write control values to shared_data
    send_controls_task:
        read control values → pack struct → send over TCP
"""

import struct
import time

import networking.camera_client as cam
from networking.control_server import clear_control_conn, get_control_conn
from perception.token_detector import detect_tokens
try:
    from perception.token_detector import get_recent_collections as _get_recent_collections
    _HAS_COLLECTION_TRACKER = True
except ImportError:
    _HAS_COLLECTION_TRACKER = False
from perception.scene_detector import detect_scene
from strategy.state_machine import DriveState, StateMachine
from strategy.event_handler import handle_events
from control.commander import Commander
from core.shared_state import data_lock, shared_data
from config import DEFAULT_ACCELERATION, FRAME_STALENESS_THRESHOLD, TACTICAL_WIN_NET_SCORE

# Single instances shared across all cycles
_state_machine = StateMachine()
_commander = Commander()


# ---------------------------------------------------------------------------
# Task functions — one per RTTask defined in main.py
# ---------------------------------------------------------------------------

def read_front_camera_task() -> None:
    """Capture the latest front camera frame and publish it to shared_data."""
    cam.read_single_camera(cam.front_camera_sock, "Front Camera", 'latest_front_frame')


def read_back_camera_task() -> None:
    """Capture the latest back camera frame and publish it to shared_data."""
    cam.read_single_camera(cam.back_camera_sock, "Back Camera", 'latest_back_frame')


def processing_task() -> None:
    """
    Full perception → strategy → control pipeline.

    Steps:
        1. Read latest_front_frame and latest_back_frame from shared_data under data_lock.
        2. Return early if front_frame is None (camera not yet connected).
        3. Call detect_tokens(front_frame)                      → token_detections.
        4. Call detect_scene(front_frame, back_frame)           → scene_state.
        5. Call handle_events(scene_state, _state_machine).
        6. Call _state_machine.update(token_detections, scene_state)
                                                               → (_state, steering_target, accel_target).
        7. Call _commander.generate_controls(steering_target, accel_target)
                                                               → (steering_input, acceleration_input).
        8. Write token_detections, scene_state, steering_input, acceleration_input
           to shared_data under data_lock.
    """
    # Step 1: Read frames and Phase 2/3 event state under lock
    with data_lock:
        front_frame = shared_data['latest_front_frame']
        back_frame = shared_data['latest_back_frame']
        front_frame_time = shared_data.get('front_frame_time')
        phase3_snapshot = {
            # Phase 2 keys
            'game_start_time':      shared_data.get('game_start_time'),
            'low_light_active':     shared_data.get('low_light_active', False),
            'light_restored':       shared_data.get('light_restored', False),
            'chasing_car_count':    shared_data.get('chasing_car_count', 0),
            'chasing_car_active':   shared_data.get('chasing_car_active', False),
            'police_active':        shared_data.get('police_active', False),
            'police_start_time':    shared_data.get('police_start_time'),
            'police_red_collected': shared_data.get('police_red_collected', False),
            # Phase 3 keys
            'golden_lane_active':     shared_data.get('golden_lane_active', False),
            'golden_lane_number':     shared_data.get('golden_lane_number'),
            'golden_lane_start_time': shared_data.get('golden_lane_start_time'),
            'golden_lane_passed':     shared_data.get('golden_lane_passed', False),
            'green_collected':        shared_data.get('green_collected', 0),
            'red_collected':          shared_data.get('red_collected', 0),
            'net_token_score':        shared_data.get('net_token_score', 0),
            'darkness_passed':        shared_data.get('darkness_passed', False),
            'police_passed':          shared_data.get('police_passed', False),
            'chasing_car_a_passed':   shared_data.get('chasing_car_a_passed', False),
            'chasing_car_b_passed':   shared_data.get('chasing_car_b_passed', False),
            'tactical_win_achieved':  shared_data.get('tactical_win_achieved', False),
        }

    # Step 2: Early return if no front frame yet
    if front_frame is None:
        return

    # Stale-frame guard: if the last decoded frame is older than the threshold,
    # hold the last safe output instead of driving on outdated perception.
    if front_frame_time is not None and (time.time() - front_frame_time) > FRAME_STALENESS_THRESHOLD:
        print("[processing_task] WARNING: Front frame is stale — holding last safe output.")
        with data_lock:
            shared_data['steering_input'] = 0.0
            shared_data['acceleration_input'] = DEFAULT_ACCELERATION
        return

    # Initialise fallback outputs (car drives forward if pipeline fails)
    token_detections: list = []
    scene_state = None
    steering_input: float = 0.0
    acceleration_input: float = DEFAULT_ACCELERATION
    _state = None

    # Step 3: Detect tokens — pass police_mode and golden lane args
    try:
        token_detections = detect_tokens(
            front_frame,
            police_mode=phase3_snapshot['police_active'],
            golden_lane_active=phase3_snapshot['golden_lane_active'],
            golden_lane_number=phase3_snapshot['golden_lane_number'],
        )
    except Exception as exc:
        print(f"[processing_task][detect_tokens] Error: {exc}")

    # Step 3b: Token collection counting (Phase 3)
    if _HAS_COLLECTION_TRACKER:
        try:
            collected = _get_recent_collections()
            if collected:
                with data_lock:
                    for token_type in collected:
                        if token_type == 'green':
                            shared_data['green_collected'] += 1
                        elif token_type == 'red':
                            shared_data['red_collected'] += 1
                        shared_data['net_token_score'] = (
                            shared_data['green_collected'] - shared_data['red_collected']
                        )
                    print(
                        f"[processing_task] Collection: {collected} | "
                        f"net_token_score={shared_data['net_token_score']}"
                    )
        except Exception as exc:
            print(f"[processing_task][get_recent_collections] Error: {exc}")

    # Step 4: Detect scene
    try:
        scene_state = detect_scene(front_frame, back_frame)
    except Exception as exc:
        print(f"[processing_task][detect_scene] Error: {exc}")

    # Step 5: Handle events — pass live shared_data dict (by reference) so event handler
    # can write Phase 2/3 state without importing shared_state directly
    try:
        handle_events(scene_state, shared_data, _state_machine)
    except Exception as exc:
        print(f"[processing_task][handle_events] Error: {exc}")

    # Step 6: State machine update — pass live shared_data so the state machine can
    # write back one-shot flags (light_restored, police_red_collected, etc.)
    try:
        _state, steering_target, accel_target = _state_machine.update(
            token_detections, scene_state, shared_data
        )
    except Exception as exc:
        print(f"[processing_task][state_machine.update] Error: {exc}")
        steering_target, accel_target = 0.0, DEFAULT_ACCELERATION

    # Step 7: Generate concrete control signals; emergency mode bypasses tap delay
    try:
        is_emergency = (_state == DriveState.EMERGENCY_LANE_CHANGE)
        steering_input, acceleration_input = _commander.generate_controls(
            steering_target, accel_target, emergency=is_emergency
        )
    except Exception as exc:
        print(f"[processing_task][commander.generate_controls] Error: {exc}")

    # Step 8: Write outputs under lock
    with data_lock:
        shared_data['token_detections'] = token_detections
        shared_data['scene_state'] = scene_state
        shared_data['steering_input'] = steering_input
        shared_data['acceleration_input'] = acceleration_input

    # Step 9: Tactical win check (Phase 3) — one-shot, fires once and stays True
    with data_lock:
        if not shared_data['tactical_win_achieved']:
            all_events_passed = (
                shared_data.get('darkness_passed', False)
                and shared_data.get('police_passed', False)
                and shared_data.get('chasing_car_a_passed', False)
                and shared_data.get('chasing_car_b_passed', False)
                and shared_data.get('golden_lane_passed', False)
            )
            if all_events_passed and shared_data.get('net_token_score', 0) >= TACTICAL_WIN_NET_SCORE:
                shared_data['tactical_win_achieved'] = True
                print(
                    f"[processing_task] *** TACTICAL WIN ACHIEVED *** "
                    f"net_score={shared_data['net_token_score']}, all event flags True"
                )


def send_controls_task() -> None:
    """
    Read the latest control values and transmit them to the simulator.

    Steps:
        1. Get the active control connection via get_control_conn(); return if None.
        2. Read steering_input and acceleration_input from shared_data under data_lock.
        3. Pack as struct.pack('ff', steering_input, acceleration_input) and call sendall.
        4. On exception: print the error and call clear_control_conn().
    """
    # Step 1: Check connection
    conn = get_control_conn()
    if conn is None:
        return

    # Step 2: Read control values and Phase 2 light-penalty flags under lock
    with data_lock:
        steering_input = shared_data['steering_input']
        acceleration_input = shared_data['acceleration_input']
        low_light_active = shared_data.get('low_light_active', False)
        light_restored = shared_data.get('light_restored', False)

    # Phase 2 — Challenge 1: apply 10% speed penalty while low-light event is active
    # and the restoring action has not yet been sent.
    if low_light_active and not light_restored:
        acceleration_input *= 0.9

    # Step 3: Pack and send
    try:
        data = struct.pack('ff', steering_input, acceleration_input)
        conn.sendall(data)
    except Exception as exc:
        print(f"[send_controls_task] Control send error: {exc}")
        clear_control_conn()
