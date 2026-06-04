"""
Control server — listens for and accepts the simulator's control client connection.

Public interface:
    setup_control_server()  — blocking; run in a daemon thread from main.py
    get_control_conn()      — returns the active connection socket or None
    clear_control_conn()    — marks connection as dead (called after a send failure)
"""

import socket

import shared_state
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
    pass


def get_control_conn() -> socket.socket | None:
    """Return the active control connection socket, or None if not yet connected."""
    pass


def clear_control_conn() -> None:
    """Mark the control connection as dead (set _control_conn to None).
    Called by send_controls_task after a send failure.
    """
    global _control_conn
    pass
