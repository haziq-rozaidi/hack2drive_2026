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
}
