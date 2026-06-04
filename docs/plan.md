# Speed Trials 2D — Phase 1 Implementation Plan

*Real-Time and Concurrent Software Development — Faculty of Computing, UTM*

---

## Overview

Refactor the provided `sample_drive.py` skeleton into a clean, modular multi-file project.
The RTOS framework (`RTTask`, `TaskPriority`) is **never modified** — only the task
implementations and their supporting modules are owned by the team.

**Goal:** A complete, runnable, and maintainable project that:
- Maximises distance in 60 seconds
- Collects green tokens (+10% speed)
- Avoids red tokens (-20% speed)
- Responds to RTSE events (trailing car, police, low brightness, yellow token effects)

---

## Project Structure

```
RTSE_Phase_1_V1.0/
├── main.py                    ← Member A  — entry point & RT scheduler
├── config.py                  ← Member A  — all tunables (single source of truth)
├── shared_state.py            ← Member A  — shared data schema + lock
├── rtos.py                    ← Member A  — RTTask & TaskPriority (do not modify)
├── tasks.py                   ← Member A  — RTTask execute_func wrappers
│
├── networking/
│   ├── __init__.py
│   ├── camera_client.py       ← Member A  — camera socket connections & frame reads
│   └── control_server.py      ← Member A  — control socket server
│
├── perception/
│   ├── __init__.py
│   ├── token_detector.py      ← Member B  — green/red/yellow token detection
│   └── scene_detector.py      ← Member C  — lane offset & event detection
│
├── strategy/
│   ├── __init__.py
│   ├── state_machine.py       ← Member D  — drive state machine
│   └── event_handler.py       ← Member D  — RTSE event responses
│
└── control/
    ├── __init__.py
    └── commander.py           ← Member D  — tap-steering & control signal generation
```

---

## Shared State Contract

Defined in `shared_state.py`. **All reads and writes must be protected by `data_lock`.**
No module other than `tasks.py` should touch `shared_data` directly.

```python
shared_data = {
    # Written by camera tasks; read by processing task
    'latest_front_frame': None,      # np.ndarray | None — BGR image

    # Written by camera tasks; read by processing task
    'latest_back_frame':  None,      # np.ndarray | None — BGR image

    # Written by processing task (perception outputs)
    'token_detections':   [],        # list[dict] — see token_detector.py
    'scene_state':        None,      # dict | None — see scene_detector.py

    # Written by processing task (control outputs); read by control task
    'steering_input':     0.0,       # float in [-1.0, 1.0]
    'acceleration_input': 0.0,       # float in [-1.0, 1.0]
}
```

---

## Member A — Infrastructure & Integration

**Scope:** Everything that connects the simulator to the team's code.  
**Files owned:** `main.py`, `config.py`, `shared_state.py`, `rtos.py`, `tasks.py`,
`networking/camera_client.py`, `networking/control_server.py`, and all `__init__.py` stubs.

### Responsibilities

1. **`config.py`** — Centralise every magic number:
   - Network ports and hosts
   - Task periods
   - HSV color bounds (initial defaults; tuned by Member B)
   - Scene detection thresholds (tuned by Member C)
   - Steering tap duration, lane-change hold time (tuned by Member D)

2. **`shared_state.py`** — Define `shared_data`, `data_lock`, and `stop_event`
   (`threading.Event` for clean shutdown).

3. **`rtos.py`** — Migrate `RTTask` and `TaskPriority` from `sample_drive.py` verbatim.
   Replace the `is_running` global with `stop_event.is_set()`.

4. **`networking/camera_client.py`** — Migrate `setup_cameras()` and
   `read_single_camera()` from `sample_drive.py`.

5. **`networking/control_server.py`** — Migrate `setup_control_server()`. Expose
   `get_control_conn()` and `clear_control_conn()` for use by `tasks.py`.

6. **`tasks.py`** — Write the four `execute_func` wrappers:
   - `read_front_camera_task()` — delegates to `camera_client.read_single_camera()`
   - `read_back_camera_task()` — delegates to `camera_client.read_single_camera()`
   - `processing_task()` — calls perception → event handler → state machine → commander;
     all results written to `shared_data` under `data_lock`
   - `send_controls_task()` — reads `shared_data`, packs `struct('ff', ...)`, sends

7. **`main.py`** — Instantiate `RTTask` objects with scheduling parameters, start them,
   and handle `KeyboardInterrupt` → `stop_event.set()`.

### Deliverables

- All network connections work end-to-end with the simulator
- System starts and camera windows appear without errors
- Stubbed `processing_task()` (no perception yet) keeps the car driving forward at `acceleration_input = 1.0`
- `config.py` reviewed and agreed upon by all members before they start

### Interfaces Exposed to Other Members

| Consumed by | Symbol | Contract |
|---|---|---|
| Members B & C | `config.py` constants | All HSV bounds, thresholds as named constants |
| Member B | `shared_data['latest_front_frame']` | `np.ndarray` (BGR) or `None` |
| Member C | `shared_data['latest_back_frame']` | `np.ndarray` (BGR) or `None` |
| Member D | `shared_data['token_detections']` | `list[dict]` — see token_detector contract |
| Member D | `shared_data['scene_state']` | `dict` — see scene_detector contract |

### Dependencies

None — Member A defines all contracts that others depend on.

---

## Member B — Token Perception

**Scope:** Detect green, red, and yellow tokens in the front camera frame.  
**File owned:** `perception/token_detector.py`

### Responsibilities

Implement `detect_tokens(frame: np.ndarray) -> list[dict]`.

Each returned dict:
```python
{
    'type':   'green' | 'red' | 'yellow',
    'center': (int, int),           # (x, y) pixel coordinates
    'area':   float,                # contour area in pixels²
    'bbox':   (int, int, int, int), # (x, y, w, h) bounding rectangle
}
```

Implementation steps:
1. Convert frame to HSV colour space.
2. Apply `cv2.inRange()` with bounds from `config.py` (tune these values).
3. Red requires **two** ranges (hue wraps at 0/180) combined with `cv2.bitwise_or`.
4. Find contours; filter by `MIN_TOKEN_AREA`; compute centre and bounding rect.
5. Return list sorted by area descending (largest = most relevant).

### Deliverables

- `detect_tokens()` returns correct detections for all three colours
- Offline test: capture a screenshot from the simulator; call `detect_tokens()`;
  draw bounding boxes with `cv2.rectangle()`; save output image
- Tuned HSV bounds in `config.py` (tested under different lighting conditions)

### Interfaces

| Input | Type | Source |
|---|---|---|
| `frame` | `np.ndarray` (BGR) | `shared_data['latest_front_frame']` via `tasks.py` |
| HSV bounds | constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| Return value | `list[dict]` | `tasks.py` → `shared_data['token_detections']` → Member D |

### Dependencies

- `config.py` must be finalised before tuning (Member A)
- No dependency on Members C or D

---

## Member C — Scene & Event Perception

**Scope:** Estimate lane position; detect trailing car, low brightness.  
**File owned:** `perception/scene_detector.py`

### Responsibilities

Implement `detect_scene(front_frame, back_frame) -> dict`.

Returned dict (all keys always present):
```python
{
    'lane_center_offset':    float,  # pixels; negative = car left of centre
    'trailing_car_detected': bool,
    'brightness_low':        bool,
}
```

Implementation steps:

**Lane offset** (`_estimate_lane_offset`):
- Crop the bottom third of `front_frame` (road is in the lower portion).
- Convert to greyscale → Gaussian blur → Canny edges.
- Sum edge pixels per column; find columns above 30% of the max.
- `offset = mean(lane_cols) - LANE_CENTER_PIXEL`

**Low brightness** (`_check_low_brightness`):
- `np.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)) < LOW_BRIGHTNESS_THRESHOLD`

**Trailing car** (`_detect_trailing_car`):
- Run Canny on `back_frame`.
- Find contours wider than `TRAILING_CAR_WIDTH_RATIO * frame_width` and
  taller than 30% of frame height.
- Area must exceed `TRAILING_CAR_MIN_AREA_RATIO * frame_area`.

### Deliverables

- `detect_scene()` returns correct values for normal driving, low brightness, and trailing car
- Offline test: load screenshots of each scenario; print the returned dict
- Tuned threshold constants contributed to `config.py`

### Interfaces

| Input | Type | Source |
|---|---|---|
| `front_frame` | `np.ndarray` (BGR) or `None` | `shared_data['latest_front_frame']` |
| `back_frame` | `np.ndarray` (BGR) or `None` | `shared_data['latest_back_frame']` |
| Thresholds | constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| Return value | `dict` | `tasks.py` → `shared_data['scene_state']` → Member D |

### Dependencies

- `config.py` must be finalised (Member A)
- No dependency on Members B or D

---

## Member D — Strategy & Control

**Scope:** Drive state machine, RTSE event responses, and control signal generation.  
**Files owned:** `strategy/state_machine.py`, `strategy/event_handler.py`,
`control/commander.py`

### Responsibilities

#### `strategy/state_machine.py` — `StateMachine`

States:
```
CRUISE | LANE_CHANGE_LEFT | LANE_CHANGE_RIGHT | COLLECT_TOKEN | AVOID_TOKEN | RESPOND_EVENT
```

Public method:
```python
def update(token_detections: list[dict], scene_state: dict) -> (DriveState, float, float):
    # Returns (state, steering_target, accel_target)
```

Priority order (highest first):
1. Timed lane change in progress → hold steering until `LANE_CHANGE_HOLD_TIME` expires
2. Trailing car → `LANE_CHANGE_LEFT`
3. Red token nearby (`center_y > TOKEN_NEAR_Y`) → lane change away from token
4. Green token nearby → steer toward token centre (within `TOKEN_CENTER_DEADBAND`)
5. Default → `CRUISE`, `steering = 0.0`, `accel = 1.0`

Also expose:
```python
def force_lane_change(direction: str) -> None:  # 'left' | 'right'
```

#### `strategy/event_handler.py`

```python
def handle_events(scene_state: dict, state_machine: StateMachine) -> None
```

- Trailing car → `state_machine.force_lane_change('left')` if not already changing lanes
- Low brightness → placeholder (extend when simulator headlight API is known)
- Yellow events (camera corruption, delays) → detected as frame anomalies by Member C;
  state machine falls back to `CRUISE` (straight, full speed) when no detections available

#### `control/commander.py` — `Commander`

```python
def generate_controls(steering_target: float, accel_target: float) -> (float, float)
```

Implements **tap steering** as required by the game rules:
```
steering = 0.0 → target_value (held for STEERING_TAP_DURATION) → 0.0
```
Acceleration is passed through directly.

### Deliverables

- Unit tests for `StateMachine.update()` using hardcoded mock inputs for each scenario
- Unit test for `Commander`: verify steering tap timing is correct
- Tuned `LANE_CHANGE_HOLD_TIME`, `STEERING_TAP_DURATION`, `TOKEN_NEAR_Y`,
  `TOKEN_CENTER_DEADBAND` contributed to `config.py`

### Interfaces

| Input | Type | Source |
|---|---|---|
| `token_detections` | `list[dict]` | `tasks.py` (from Member B) |
| `scene_state` | `dict` | `tasks.py` (from Member C) |
| Timing constants | constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| `(steering_input, acceleration_input)` | `(float, float)` | `tasks.py` → `shared_data` → control task |

### Dependencies

- `config.py` must be finalised (Member A)
- Token detection dict schema from Member B (documented above — no code dependency)
- Scene state dict schema from Member C (documented above — no code dependency)
- Can be fully developed and unit-tested against mock data before integration

---

## Data & Control Flow

```
[Simulator]
    │ camera frames (TCP 8080, 8082)
    ▼
[camera_client.py]  ──write──▶  shared_data['latest_front_frame']
                                shared_data['latest_back_frame']
                                       │
                                       │ read (data_lock)
                                       ▼
                            [token_detector.py]   ──── detect_tokens(front_frame)
                            [scene_detector.py]   ──── detect_scene(front_frame, back_frame)
                                       │
                                       ▼
                            [event_handler.py]    ──── handle_events(scene_state, sm)
                            [state_machine.py]    ──── sm.update(detections, scene_state)
                                       │
                                       ▼
                            [commander.py]        ──── generate_controls(steer, accel)
                                       │
                                       │ write (data_lock)
                                       ▼
                                shared_data['steering_input']
                                shared_data['acceleration_input']
                                       │
                                       │ read (data_lock)
                                       ▼
                            [control_server.py]   ──── struct.pack('ff', ...) ──▶ [Simulator]
                                                            (TCP 8081)
```

---

## Phase 1 Work Parallelisation

```
Day 1   Member A: Finalise config.py, shared_state.py, rtos.py, networking/, stubs
        ─────────────────────────────────────────────────────────────────────────────
Day 2+  Member A: tasks.py, main.py (wire everything), integration testing
        Member B: token_detector.py + offline tests (parallel)
        Member C: scene_detector.py + offline tests (parallel)
        Member D: state_machine.py, event_handler.py, commander.py + unit tests (parallel)
        ─────────────────────────────────────────────────────────────────────────────
Final   All: integration run with simulator; tune config.py constants
```

**Merge conflict risk is minimal** because each member owns non-overlapping files.
The only shared file is `config.py` — changes should be communicated and merged carefully.

---

## Verification Checklist

- [ ] `python main.py` starts without errors; camera windows appear
- [ ] Member B: offline token detection test passes for all three colours
- [ ] Member C: offline scene detection test passes for lane offset, low brightness, trailing car
- [ ] Member D: state machine unit tests pass for all priority scenarios
- [ ] Member D: commander tap timing test produces correct pulse durations
- [ ] Full 60-second run: car moves forward, avoids red tokens, collects green tokens
- [ ] Full 60-second run: car responds to trailing car event (lane change)
- [ ] Final score reviewed; `config.py` constants tuned for best performance

---

## Scope Decisions

| Decision | Rationale |
|---|---|
| No YOLO/ML for Phase 1 | HSV segmentation is fast enough for the 5ms task budget |
| `sample_drive.py` kept as-is | Legacy reference; `main.py` replaces it entirely |
| `config.py` is the only shared mutable file | Minimises merge conflicts |
| Perception runs in `processing_task` (MEDIUM) | Keeps camera tasks (HIGH) unblocked |
| Back camera used only for trailing car detection | Front camera handles all token detection |
