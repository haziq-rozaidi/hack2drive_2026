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
from shared_state import data_lock, shared_data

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
        1. Read latest frames from shared_data (thread-safe read).
        2. Run token detector and scene detector on the front frame.
        3. Pass results through the event handler and state machine.
        4. Generate final control signals via the commander.
        5. Write perception outputs and control values back to shared_data.
    """
    # --- 1. Read frames ---
    with data_lock:
        front_frame = shared_data['latest_front_frame']
        back_frame = shared_data['latest_back_frame']

    if front_frame is None:
        return

    # --- 2. Perception ---
    token_detections = detect_tokens(front_frame)
    scene_state = detect_scene(front_frame, back_frame)

    # --- 3. Strategy ---
    handle_events(scene_state, _state_machine)
    _state, steering_target, accel_target = _state_machine.update(token_detections, scene_state)

    # --- 4. Control ---
    steering_input, acceleration_input = _commander.generate_controls(steering_target, accel_target)

    # --- 5. Publish ---
    with data_lock:
        shared_data['token_detections'] = token_detections
        shared_data['scene_state'] = scene_state
        shared_data['steering_input'] = steering_input
        shared_data['acceleration_input'] = acceleration_input


def send_controls_task() -> None:
    """Read the latest control values and transmit them to the simulator."""
    conn = get_control_conn()
    if conn is None:
        return

    with data_lock:
        steering_input = shared_data['steering_input']
        acceleration_input = shared_data['acceleration_input']

    try:
        data = struct.pack('ff', steering_input, acceleration_input)
        conn.sendall(data)
    except Exception as e:
        print(f"[SendControls] Connection lost: {e}")
        clear_control_conn()
