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

from core import shared_state
from core.rtos import RTTask, TaskPriority
from networking.camera_client import setup_cameras
from networking.control_server import setup_control_server
from core.tasks import (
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
    print("Initializing Speed Trials 2D...")

    # Start network connection threads (daemon so they die if main exits early)
    threading.Thread(target=setup_control_server, daemon=True).start()
    threading.Thread(target=setup_cameras, daemon=True).start()

    print("\n--- Starting Real-Time Tasks (awaiting connections dynamically) ---\n")

    # Instantiate four RTTask objects with scheduling parameters from config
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

    # Start all four RT tasks
    t_front_camera.start()
    t_back_camera.start()
    t_processing.start()
    t_controls.start()

    # Record the wall-clock time when all tasks are live (used by Phase 2 event handler
    # to compute elapsed time for challenge windows)
    with shared_state.data_lock:
        shared_state.shared_data['game_start_time'] = time.time()
    print(f"game_start_time recorded: {shared_state.shared_data['game_start_time']:.3f}")

    # Keep main thread alive until stop_event is set or Ctrl+C received
    # Run OpenCV GUI window updates in the main thread at ~30 FPS
    try:
        while not shared_state.stop_event.is_set():
            with shared_state.data_lock:
                front_frame = shared_state.shared_data.get('latest_front_frame')
                back_frame = shared_state.shared_data.get('latest_back_frame')

            try:
                if front_frame is not None:
                    front_resized = cv2.resize(front_frame, (640, 480))
                    cv2.imshow("Front Camera", front_resized)
                if back_frame is not None:
                    back_resized = cv2.resize(back_frame, (640, 480))
                    cv2.imshow("Back Camera", back_resized)
            except Exception as e:
                print(f"[GUI] Display error: {e}")

            # cv2.waitKey(30) pumps the GUI event queue and limits rendering to ~30 FPS
            if cv2.waitKey(30) & 0xFF == 27:  # Stop on ESC key
                print("\nESC key pressed. Stopping system...")
                shared_state.stop_event.set()
                break
    except KeyboardInterrupt:
        print("\nKeyboard Interrupt detected. Stopping system...")
        shared_state.stop_event.set()

    # Wait for all RT tasks to finish their current cycle cleanly
    t_front_camera.join()
    t_back_camera.join()
    t_processing.join()
    t_controls.join()

    # Close networking resources
    import networking.camera_client as _cam
    import networking.control_server as _ctrl
    if _cam.front_camera_sock:
        _cam.front_camera_sock.close()
    if _cam.back_camera_sock:
        _cam.back_camera_sock.close()
    conn = _ctrl.get_control_conn()
    if conn is not None:
        conn.close()
    cv2.destroyAllWindows()
    print("System stopped cleanly.")


if __name__ == '__main__':
    main()
