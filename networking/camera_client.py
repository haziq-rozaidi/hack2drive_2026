"""
Camera client — connects to the simulator's front and back camera TCP streams.

Public interface:
    front_camera_sock   — module-level socket (None until setup_cameras() connects)
    back_camera_sock    — module-level socket (None until setup_cameras() connects)
    setup_cameras()     — blocking; run in a daemon thread from main.py
    read_single_camera(sock, window_name, data_key)
                        — read the latest frame, decode it, write to shared_data
"""

import select
import socket
import time

import cv2
import numpy as np

import shared_state
from shared_state import data_lock, shared_data
from config import CAMERA_HOST, FRONT_CAMERA_PORT, BACK_CAMERA_PORT

# Module-level sockets — assigned once by setup_cameras(); read by task wrappers
front_camera_sock: socket.socket | None = None
back_camera_sock: socket.socket | None = None


def setup_cameras() -> None:
    """Connect to both camera streams. Blocks until both are connected."""
    global front_camera_sock, back_camera_sock

    print("Connecting to Cameras...")
    front_connected = False
    back_connected = False

    while not shared_state.stop_event.is_set() and not (front_connected and back_connected):
        if not front_connected:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1.0)
                s.connect((CAMERA_HOST, FRONT_CAMERA_PORT))
                front_camera_sock = s
                print("Connected to Front Camera successfully.")
                front_connected = True
            except Exception:
                pass

        if not back_connected:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1.0)
                s.connect((CAMERA_HOST, BACK_CAMERA_PORT))
                back_camera_sock = s
                print("Connected to Back Camera successfully.")
                back_connected = True
            except Exception:
                pass

        if not (front_connected and back_connected):
            time.sleep(1)


def read_single_camera(
    sock: socket.socket | None,
    window_name: str,
    data_key: str,
) -> None:
    """
    Read the latest available frame from a camera socket and write it to shared_data.

    Drains the socket queue so the frame is always the most recent one.

    Args:
        sock:        Connected camera socket (or None if not yet connected).
        window_name: OpenCV window title used for display.
        data_key:    Key in shared_data to write the decoded np.ndarray frame.
    """
    if sock is None:
        return

    try:
        latest_frame_data: bytes | None = None

        # --- Read first frame ---
        sock.settimeout(None)
        length_bytes = sock.recv(4)
        if not length_bytes:
            return

        image_length = int.from_bytes(length_bytes, 'little')
        received_bytes = _recv_exact(sock, image_length)
        if received_bytes is not None:
            latest_frame_data = received_bytes

        # --- Drain queue: keep reading until no more data is immediately available ---
        while not shared_state.stop_event.is_set():
            readable, _, _ = select.select([sock], [], [], 0.0)
            if not readable:
                break

            sock.settimeout(1.0)
            length_bytes = sock.recv(4)
            if not length_bytes:
                return
            image_length = int.from_bytes(length_bytes, 'little')
            received_bytes = _recv_exact(sock, image_length)
            if received_bytes is not None:
                latest_frame_data = received_bytes

        # --- Decode and publish ---
        if latest_frame_data is not None:
            np_arr = np.frombuffer(latest_frame_data, np.uint8)
            frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            if frame is not None:
                with data_lock:
                    shared_data[data_key] = frame

                frame_resized = cv2.resize(frame, (640, 480))
                cv2.imshow(window_name, frame_resized)
                cv2.waitKey(1)

    except Exception:
        pass


def _recv_exact(sock: socket.socket, length: int) -> bytes | None:
    """Receive exactly `length` bytes from `sock`. Returns None on failure."""
    received = b''
    while len(received) < length and not shared_state.stop_event.is_set():
        packet = sock.recv(length - len(received))
        if not packet:
            return None
        received += packet
    return received if len(received) == length else None
