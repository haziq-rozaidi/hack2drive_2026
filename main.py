"""
Speed Trials 2D — Main Entry Point

Initialises network connections and launches all real-time tasks.
Run with:
    python main.py

Press Ctrl+C to terminate cleanly.
"""

import threading
import time

import cv2

import shared_state
from rtos import RTTask, TaskPriority
from networking.camera_client import setup_cameras
from networking.control_server import setup_control_server
from tasks import (
    read_front_camera_task,
    read_back_camera_task,
    processing_task,
    send_controls_task,
)
from config import (
    CAMERA_TASK_PERIOD,
    PROCESSING_TASK_PERIOD,
    CONTROL_TASK_PERIOD,
)


def main() -> None:
    # TODO: Start network connection threads (daemon=True) for:
    #         setup_control_server  — listens for the simulator control client
    #         setup_cameras         — connects to front (8080) and back (8082) camera streams

    # TODO: Instantiate four RTTask objects with the correct scheduling parameters:
    #   t_front_camera — name="ReadFrontCamera", period=CAMERA_TASK_PERIOD,
    #                    priority=TaskPriority.HIGH, execute_func=read_front_camera_task
    #   t_back_camera  — name="ReadBackCamera",  period=CAMERA_TASK_PERIOD,
    #                    priority=TaskPriority.HIGH, execute_func=read_back_camera_task
    #   t_processing   — name="Processing",      period=PROCESSING_TASK_PERIOD,
    #                    priority=TaskPriority.MEDIUM, execute_func=processing_task
    #   t_controls     — name="SendControls",    period=CONTROL_TASK_PERIOD,
    #                    priority=TaskPriority.HIGH, execute_func=send_controls_task

    # TODO: Start all four RTTask threads

    # TODO: Keep the main thread alive until shared_state.stop_event is set.
    #       Catch KeyboardInterrupt and call shared_state.stop_event.set() to trigger shutdown.

    # TODO: Join all four RTTask threads so they finish their current cycle cleanly.

    # TODO: Close networking resources:
    #         networking.camera_client.front_camera_sock (if open)
    #         networking.camera_client.back_camera_sock  (if open)
    #         networking.control_server.get_control_conn() (if not None)
    #       Then call cv2.destroyAllWindows().
    pass


if __name__ == '__main__':
    main()
