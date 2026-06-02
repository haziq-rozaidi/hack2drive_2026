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
    print("Initialising Speed Trials 2D...")

    # --- Network connections (non-blocking — each runs in its own daemon thread) ---
    threading.Thread(target=setup_control_server, daemon=True).start()
    threading.Thread(target=setup_cameras, daemon=True).start()

    print("\n--- Starting Real-Time Tasks ---\n")

    # --- Define RT tasks with explicit scheduling parameters ---
    t_front_camera = RTTask(
        name="ReadFrontCamera",
        period=CAMERA_TASK_PERIOD,
        priority=TaskPriority.HIGH,
        execute_func=read_front_camera_task,
    )
    t_back_camera = RTTask(
        name="ReadBackCamera",
        period=CAMERA_TASK_PERIOD,
        priority=TaskPriority.HIGH,
        execute_func=read_back_camera_task,
    )
    t_processing = RTTask(
        name="Processing",
        period=PROCESSING_TASK_PERIOD,
        priority=TaskPriority.MEDIUM,
        execute_func=processing_task,
    )
    t_controls = RTTask(
        name="SendControls",
        period=CONTROL_TASK_PERIOD,
        priority=TaskPriority.HIGH,
        execute_func=send_controls_task,
    )

    # --- Start all tasks concurrently ---
    t_front_camera.start()
    t_back_camera.start()
    t_processing.start()
    t_controls.start()

    # --- Keep main thread alive; handle Ctrl+C for clean shutdown ---
    try:
        while not shared_state.stop_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutdown requested — stopping tasks...")
        shared_state.stop_event.set()

    # --- Wait for tasks to finish their current cycle ---
    t_front_camera.join()
    t_back_camera.join()
    t_processing.join()
    t_controls.join()

    # --- Close network resources ---
    import networking.camera_client as cam
    import networking.control_server as ctrl

    if cam.front_camera_sock:
        cam.front_camera_sock.close()
    if cam.back_camera_sock:
        cam.back_camera_sock.close()
    conn = ctrl.get_control_conn()
    if conn:
        conn.close()

    cv2.destroyAllWindows()
    print("System terminated cleanly.")


if __name__ == '__main__':
    main()
