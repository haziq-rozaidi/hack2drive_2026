"""
Shared state container for inter-task communication.

Rules:
  - All reads and writes to `shared_data` must be guarded by `data_lock`.
  - Only tasks.py should read/write `shared_data` directly.
  - Set `stop_event` to signal all RT tasks to terminate cleanly.
"""

import threading
from typing import Any

# Signal to gracefully shut down all RT tasks — call stop_event.set() to stop
stop_event: threading.Event = threading.Event()

# Protects all reads and writes to shared_data
data_lock: threading.Lock = threading.Lock()

# Central shared data store
shared_data: dict[str, Any] = {
    # ---- Camera frames ----
    # Written by camera tasks; read by processing task
    'latest_front_frame': None,      # np.ndarray (BGR) | None
    'latest_back_frame':  None,      # np.ndarray (BGR) | None

    # ---- Perception outputs ----
    # Written by processing task after calling perception modules
    'token_detections': [],          # list[dict] — see perception/token_detector.py
    #   Each dict: {'type': 'green'|'red'|'yellow', 'center': (x,y), 'area': float, 'bbox': (x,y,w,h)}

    'scene_state': None,             # dict | None — see perception/scene_detector.py
    #   Keys: 'lane_center_offset' (float), 'trailing_car_detected' (bool), 'brightness_low' (bool)

    # ---- Control outputs ----
    # Written by processing task; read by control task
    'steering_input':     0.0,       # float in [-1.0, 1.0]  (negative=left, positive=right)
    'acceleration_input': 0.0,       # float in [-1.0, 1.0]  (negative=reverse, positive=forward)

    # =========================================================
    # Phase 2 — extended state (do not read/write directly;
    # access only through tasks.py under data_lock)
    # =========================================================

    # ---- Frame health ----
    # Written by camera_client after each successfully decoded frame
    'front_frame_time': None,        # float | None — time.time() of last good front frame
    'back_frame_time':  None,        # float | None — time.time() of last good back frame

    # ---- Game timeline ----
    # Written once by main.py immediately after all RT tasks are started
    'game_start_time':  None,        # float | None — time.time() when tasks were launched

    # ---- Challenge 1 — Low Light ----
    # Written by event_handler; read by tasks.py (10% penalty) and state_machine
    'low_light_active': False,       # bool — True while brightness is below threshold
    'light_restored':   False,       # bool — True after acc=-1.0 sent (one-shot guard)

    # ---- Challenge 2 — Chasing Car ----
    # Written by event_handler; read by state_machine
    'chasing_car_count':  0,         # int — rising-edge count of appearances (0 / 1 / 2)
    'chasing_car_active': False,     # bool — True while trailing car is currently visible

    # ---- Challenge 3 — Police Car ----
    # Written by event_handler; read by state_machine
    'police_active':        False,   # bool — True while the police event window is open
    'police_start_time':    None,    # float | None — time.time() when event started
    'police_red_collected': False,   # bool — True once red token collected during event
}
