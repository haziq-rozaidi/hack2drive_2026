"""
Control server — listens for and accepts the simulator's control client connection.

Public interface:
    setup_control_server()  — blocking; run in a daemon thread from main.py
    get_control_conn()      — returns the active connection socket or None
    clear_control_conn()    — marks connection as dead (called after a send failure)
"""

import socket

from core import shared_state
from config import CONTROL_HOST, CONTROL_PORT

_control_conn: socket.socket | None = None


def setup_control_server() -> None:
    """Listen for and accept a single control client connection from the simulator.

    Steps:
        1. Create a TCP socket, set SO_REUSEADDR, bind to (CONTROL_HOST, CONTROL_PORT), listen.
        2. Set settimeout(1.0) so the accept loop can check stop_event periodically.
        3. Loop: try server_sock.accept(); on socket.timeout continue; on success assign
           the connection to _control_conn and break.
        4. Close server_sock in a finally block.
    """
    global _control_conn
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((CONTROL_HOST, CONTROL_PORT))
    server_sock.listen()
    server_sock.settimeout(1.0)
    print(f"Control server listening on {CONTROL_HOST}:{CONTROL_PORT}")
    try:
        while not shared_state.stop_event.is_set():
            try:
                conn, addr = server_sock.accept()
                print(f"Control client connected from {addr}")
                _control_conn = conn
                break
            except socket.timeout:
                continue
    finally:
        server_sock.close()


def get_control_conn() -> socket.socket | None:
    """Return the active control connection socket, or None if not yet connected."""
    return _control_conn


def clear_control_conn() -> None:
    """Mark the control connection as dead (set _control_conn to None).
    Called by send_controls_task after a send failure.
    """
    global _control_conn
    _control_conn = None
