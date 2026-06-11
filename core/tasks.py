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

import networking.camera_client as cam
from networking.control_server import clear_control_conn, get_control_conn
from perception.token_detector import detect_tokens
from perception.scene_detector import detect_scene
from strategy.state_machine import StateMachine
from strategy.event_handler import handle_events
from control.commander import Commander
from core.shared_state import data_lock, shared_data
from config import DEFAULT_ACCELERATION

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
    # Step 1: Read frames under lock
    with data_lock:
        front_frame = shared_data['latest_front_frame']
        back_frame = shared_data['latest_back_frame']

    # Step 2: Early return if no front frame yet
    if front_frame is None:
        return

    # Initialise fallback outputs (car drives forward if pipeline fails)
    token_detections: list = []
    scene_state = None
    steering_input: float = 0.0
    acceleration_input: float = DEFAULT_ACCELERATION

    try:
        # Step 3: Detect tokens
        token_detections = detect_tokens(front_frame)

        # Step 4: Detect scene
        scene_state = detect_scene(front_frame, back_frame)

        # Step 5: Handle events
        handle_events(scene_state, _state_machine)

        # Step 6: State machine update → (state, steering_target, accel_target)
        _state, steering_target, accel_target = _state_machine.update(
            token_detections, scene_state
        )

        # Step 7: Generate concrete control signals
        steering_input, acceleration_input = _commander.generate_controls(
            steering_target, accel_target
        )
    except Exception as exc:
        print(f"[processing_task] Pipeline error: {exc}")

    # Step 8: Write outputs under lock
    with data_lock:
        shared_data['token_detections'] = token_detections
        shared_data['scene_state'] = scene_state
        shared_data['steering_input'] = steering_input
        shared_data['acceleration_input'] = acceleration_input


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

    # Step 2: Read control values under lock
    with data_lock:
        steering_input = shared_data['steering_input']
        acceleration_input = shared_data['acceleration_input']

    # Step 3: Pack and send
    try:
        data = struct.pack('ff', steering_input, acceleration_input)
        conn.sendall(data)
    except Exception as exc:
        print(f"[send_controls_task] Control send error: {exc}")
        clear_control_conn()
