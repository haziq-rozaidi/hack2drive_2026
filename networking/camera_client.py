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
    """Connect to both camera streams. Blocks until both are connected.

    Steps:
        1. Loop until both front and back sockets are connected (or stop_event is set).
        2. For each unconnected camera: create a TCP socket, settimeout(1.0),
           connect to (CAMERA_HOST, port), assign to the module-level variable.
        3. Sleep 1 second between attempts if either camera is still unconnected.
    """
    global front_camera_sock, back_camera_sock
    pass


def read_single_camera(
    sock: socket.socket | None,
    window_name: str,
    data_key: str,
) -> None:
    """
    Read the latest available frame from a camera socket and write it to shared_data.

    Drains the socket queue so the frame stored is always the most recent one.

    Protocol: each frame is prefixed by a 4-byte little-endian length, followed
    by that many bytes of JPEG-encoded image data.

    Steps:
        1. Return immediately if sock is None.
        2. Receive the 4-byte length prefix; decode image bytes using _recv_exact.
        3. Drain any additional queued frames using select.select with timeout=0.0,
           always keeping the last successfully received frame.
        4. Decode the final frame bytes with np.frombuffer + cv2.imdecode.
        5. Write the decoded np.ndarray to shared_data[data_key] under data_lock.
        6. Display the frame in an OpenCV window (resize to 640x480) via cv2.imshow.
        7. Wrap everything in try/except and pass on error.

    Args:
        sock:        Connected camera socket (or None if not yet connected).
        window_name: OpenCV window title used for display.
        data_key:    Key in shared_data to write the decoded np.ndarray frame.
    """
    pass


def _recv_exact(sock: socket.socket, length: int) -> bytes | None:
    """Receive exactly `length` bytes from `sock`. Returns None on failure.

    Accumulate packets in a loop until exactly `length` bytes are received,
    or stop_event is set, or the connection drops (recv returns empty bytes).
    """
    pass
