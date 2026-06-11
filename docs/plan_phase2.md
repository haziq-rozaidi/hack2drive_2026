# Speed Trials 2D — Phase 2 Implementation Plan

*Real-Time and Concurrent Software Development — Faculty of Computing, UTM*

---

## Overview

Extend the Phase 1 modular architecture to handle three new mandatory challenges introduced
in Phase 2. Before adding any new features, all known Phase 1 bugs are fixed first (Sprint 0)
to ensure a stable baseline.

**Phase 2 adds the following challenges:**

- **Challenge 1 — Low Light:** Brightness drops once during the first 10 seconds.
  Send `acceleration_input = -1.0` to restore the light. All other controls carry a
  10% speed penalty while the light is off.
- **Challenge 2 — Chasing Car:** A trailing car appears **twice**. The first occurrence
  gives 10 seconds to avoid; the second gives only **3 seconds**. Failure to avoid
  results in −50% speed.
- **Challenge 3 — Police Car:** A police car spawns for 10 seconds. The player must
  collect a **red token** during that window or lose −50% speed. Colliding with the
  police car triggers **game over**.

**Goal:** Maximise distance in 60 seconds while correctly responding to all three challenges.
The existing token collection (green) and avoidance (red — outside police events) logic is
preserved and improved.

---

## Phase 1 Bug Fixes (Sprint 0 — Required Before Sprint 2)

Member A completes these fixes first. Other members use Sprint 0 to write unit test
scaffolding and mock data for their modules. **No Sprint 2 integration work begins until
Sprint 0 is merged.**

| # | Bug | File | Fix |
|---|---|---|---|
| 1 | Negative `sleep_time` causes `ValueError` when a task overruns its period | `core/rtos.py` | `sleep_time = max(0.0, period - exec_time)`; print warning on overrun |
| 2 | No steering bounds clamping in commander | `control/commander.py` | Clamp: `steering_target = max(-1.0, min(1.0, steering_target))` |
| 3 | Low brightness event handler is a `pass` placeholder | `strategy/event_handler.py` | Full implementation (see Member D section) |
| 4 | Frame dimensions hardcoded as 640×480 in perception | `perception/token_detector.py`, `perception/scene_detector.py` | Derive all pixel thresholds from `frame.shape` at runtime |
| 5 | No stale-frame guard — system drives blind on outdated frames | `core/tasks.py` | Skip `processing_task` pipeline and hold last safe output if `front_frame_time` is older than `FRAME_STALENESS_THRESHOLD` |
| 6 | No missed-deadline logging | `core/rtos.py` | Print warning when `exec_time > period` so overruns are visible during tuning |

---

## Project Structure

The existing file layout is **unchanged**. Phase 2 extends existing files rather than
adding new ones, preserving the same ownership boundaries that minimised merge conflicts
in Phase 1.

```
RTSE_Phase_1_V1.0/
├── main.py                    ← Member A  — write game_start_time on launch
├── config.py                  ← Member A  — all Phase 2 constants added here
│
├── core/
│   ├── rtos.py                ← Member A  — sleep clamp + overrun warning (Sprint 0)
│   ├── shared_state.py        ← Member A  — extended with Phase 2 event state keys
│   └── tasks.py               ← Member A  — updated call signatures; 10% penalty logic
│
├── networking/
│   ├── camera_client.py       ← Member A  — write frame timestamps to shared_data
│   └── control_server.py      ← Member A  — no changes required
│
├── perception/
│   ├── token_detector.py      ← Member B  — police_mode param; 2-frame history buffer
│   └── scene_detector.py      ← Member C  — police car detection; trailing car proximity
│
├── strategy/
│   ├── state_machine.py       ← Member D  — 3 new states; updated priority order
│   └── event_handler.py       ← Member D  — full implementation of all 3 challenges
│
├── control/
│   └── commander.py           ← Member D  — steering clamp; emergency (no-delay) mode
│
└── tests/
    └── test_token_detector.py ← Member B  — extended with Phase 2 test cases
```

---

## Shared State Contract

`shared_state.py` carries **all** inter-task state. **All reads and writes must be
protected by `data_lock`.** No module other than `tasks.py` touches `shared_data` directly.

```python
shared_data = {
    # ── Existing keys (Phase 1) ──────────────────────────────────────────────
    'latest_front_frame':   None,   # np.ndarray | None — BGR image
    'latest_back_frame':    None,   # np.ndarray | None — BGR image
    'token_detections':     [],     # list[dict] — see token_detector contract
    'scene_state':          None,   # dict | None — see scene_detector contract
    'steering_input':       0.0,    # float in [-1.0, 1.0]
    'acceleration_input':   0.0,    # float in [-1.0, 1.0]

    # ── Phase 2: frame health ─────────────────────────────────────────────────
    # Written by camera_client; read by tasks.py staleness guard
    'front_frame_time':     None,   # float | None — time.time() of last good frame
    'back_frame_time':      None,   # float | None — time.time() of last good frame

    # ── Phase 2: game timeline ────────────────────────────────────────────────
    # Written by main.py once on startup; read by event_handler
    'game_start_time':      None,   # float | None — time.time() when tasks launched

    # ── Phase 2: Challenge 1 — Low Light ─────────────────────────────────────
    # Written by event_handler; read by tasks.py (penalty) and state_machine
    'low_light_active':     False,  # bool — True while brightness is below threshold
    'light_restored':       False,  # bool — True after acc=-1.0 sent (one-shot guard)

    # ── Phase 2: Challenge 2 — Chasing Car ───────────────────────────────────
    # Written by event_handler; read by state_machine
    'chasing_car_count':    0,      # int — rising-edge count of appearances (0 / 1 / 2)
    'chasing_car_active':   False,  # bool — True while trailing car is currently visible

    # ── Phase 2: Challenge 3 — Police Car ────────────────────────────────────
    # Written by event_handler; read by state_machine
    'police_active':        False,  # bool — True while police event window is open
    'police_start_time':    None,   # float | None — time.time() when event started
    'police_red_collected': False,  # bool — True once red token collected during event
}
```

---

## Member A — Infrastructure & Integration

**Scope:** Bug fixes, Phase 2 config constants, shared state extension, call-signature
updates in `tasks.py`, frame timestamps, speed-penalty logic, and `game_start_time`.

**Files owned:** `main.py`, `config.py`, `core/shared_state.py`, `core/rtos.py`,
`core/tasks.py`, `networking/camera_client.py`, `networking/control_server.py`

### Responsibilities

#### Sprint 0 — Bug fixes (do first, blocking for all)

1. **`core/rtos.py`** — clamp negative sleep time; print overrun warning.
2. **`core/tasks.py`** — add stale-frame guard:
   - After acquiring `data_lock`, check `time.time() - front_frame_time > FRAME_STALENESS_THRESHOLD`.
   - If stale: skip the full pipeline; write `steering_input = 0.0`,
     `acceleration_input = DEFAULT_ACCELERATION` and return.

#### Sprint 1 — Extend config and shared state (circulate before others start Sprint 2)

3. **`config.py`** — add all Phase 2 constants:

```python
# Challenge 1 — Low Light
LOW_LIGHT_RESTORE_ACCEL   = -1.0   # sent once to restore light

# Challenge 2 — Chasing Car
CHASING_CAR_DEADLINE_1    = 10.0   # seconds to avoid on first appearance
CHASING_CAR_DEADLINE_2    = 3.0    # seconds to avoid on second appearance
LANE_CHANGE_HOLD_TIME_EMERGENCY = 0.15  # tighter hold for urgency

# Challenge 3 — Police Car
POLICE_EVENT_DURATION     = 10.0   # seconds the police window stays open
POLICE_CAR_MIN_AREA_RATIO = 0.08   # placeholder; tuned by Member C
POLICE_CAR_HSV_BLUE_LOWER = (100, 150, 100)  # placeholder; tuned by Member C
POLICE_CAR_HSV_BLUE_UPPER = (130, 255, 255)  # placeholder; tuned by Member C

# Frame health
FRAME_STALENESS_THRESHOLD = 1.0    # seconds before a frame is considered stale
```

4. **`core/shared_state.py`** — add all Phase 2 keys (see Shared State Contract above).

#### Sprint 2 — Wire Phase 2 into tasks and networking

5. **`networking/camera_client.py`** — after a successful `cv2.imdecode()`, write:
   ```python
   shared_data['front_frame_time'] = time.time()  # (or back_frame_time)
   ```

6. **`core/tasks.py`** — update `processing_task()`:
   - Pass `shared_data['police_active']` as the `police_mode` argument to `detect_tokens()`.
   - Pass a snapshot of the Phase 2 keys alongside `scene_state` into `handle_events()`.
   - Pass the same snapshot into `state_machine.update()`.

7. **`core/tasks.py`** — update `send_controls_task()`:
   - Apply 10% penalty: if `low_light_active AND NOT light_restored`, multiply
     `acceleration_input × 0.9` before packing the struct.

8. **`main.py`** — after starting all tasks, write:
   ```python
   with data_lock:
       shared_data['game_start_time'] = time.time()
   ```

### Deliverables

- All Sprint 0 bugs fixed and verified before Sprint 2 begins
- `config.py` Phase 2 constants circulated to team at start of Sprint 1
- `shared_state.py` updated schema documented and shared
- `tasks.py` updated signatures matching Members B / C / D interfaces
- 10% speed penalty applied correctly and verifiable via debug print
- Stale-frame guard tested by disconnecting a camera mid-run

### Interfaces Exposed to Other Members

| Consumed by | Symbol | Contract |
|---|---|---|
| Members B, C, D | `config.py` Phase 2 constants | All new constants as named identifiers |
| Member B | `shared_data['police_active']` | `bool` — injected by `tasks.py` as `police_mode` arg |
| Member C | `shared_data['latest_front_frame']`, `['latest_back_frame']` | `np.ndarray` (BGR) or `None` |
| Member D | `shared_data` Phase 2 keys snapshot | Passed as argument by `tasks.py`; D does not import `shared_state` directly |

### Dependencies

None — Member A defines all contracts others depend on.

---

## Member B — Token Perception

**Scope:** Improve robustness of token detection and add support for police-mode
prioritisation of red tokens.

**Files owned:** `perception/token_detector.py`, `tests/test_token_detector.py`

### Responsibilities

#### Sprint 0 — Fix hardcoded dimensions (part of global bug fix)

Replace all literal pixel values (e.g. `640`, `480`, `0.08 * 640`) with expressions
derived from `frame.shape[1]` (width) and `frame.shape[0]` (height).

#### Sprint 2 — Phase 2 features

1. **`police_mode` parameter** — extend the public function signature:

```python
def detect_tokens(frame: np.ndarray, police_mode: bool = False) -> list[dict]
```

When `police_mode=True`, annotate every red detection with `'priority': True`.
All other token types always carry `'priority': False`.
This lets Member D's state machine select priority targets without re-filtering by type.

2. **2-frame history buffer** — keep a module-level list of the previous frame's
detections (by token type and approximate centre). Only emit a detection in the current
frame if the same token type was also detected in the same region of the previous frame.
This eliminates single-frame false positives that cause unnecessary steering corrections.

3. **Dark-frame short-circuit** — if `np.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))`
is below `LOW_BRIGHTNESS_THRESHOLD`, return `[]` immediately. Avoids emitting spurious
detections from a dark or corrupted frame.

### Deliverables

- `detect_tokens()` signature updated with `police_mode` parameter
- `'priority'` field present in every returned detection dict
- 2-frame history buffer implemented and reduces flicker in live testing
- Dark-frame short-circuit returns `[]` correctly
- Updated offline tests in `test_token_detector.py`:
  - `police_mode=True` with a red token visible → `priority=True` in result
  - `police_mode=True` with a green token visible → `priority=False` in result
  - Very dark frame → returns `[]`
  - Token present in one frame only → not emitted (history check)
  - Token present in two consecutive frames → emitted correctly
- Tuned HSV bounds remain in `config.py`

### Detection Dict Contract (updated)

```python
{
    'type':     'green' | 'red' | 'yellow',
    'center':   (int, int),           # (x, y) pixel coordinates
    'area':     float,                # contour area in pixels²
    'bbox':     (int, int, int, int), # (x, y, w, h) bounding rectangle
    'priority': bool,                 # NEW — True only for red tokens in police_mode
}
```

### Interfaces

| Input | Type | Source |
|---|---|---|
| `frame` | `np.ndarray` (BGR) | `shared_data['latest_front_frame']` via `tasks.py` |
| `police_mode` | `bool` | `shared_data['police_active']` injected by `tasks.py` |
| HSV bounds | constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| Return value | `list[dict]` | `tasks.py` → `shared_data['token_detections']` → Member D |

### Dependencies

- `config.py` Phase 2 constants finalised (Member A, Sprint 1)
- No dependency on Members C or D

---

## Member C — Scene & Event Perception

**Scope:** Add police car detection to the front camera pipeline and expose a trailing
car proximity metric for urgency grading by Member D's event handler.

**Files owned:** `perception/scene_detector.py`

### Responsibilities

#### Sprint 0 — Fix hardcoded dimensions (part of global bug fix)

Replace `LANE_CENTER_PIXEL` hardcode in `_estimate_lane_offset()` with
`frame.shape[1] / 2.0` computed inline; retain the config constant as an optional
explicit override. Apply the same treatment to width/height ratios in
`_detect_trailing_car()`.

#### Sprint 2 — Phase 2 features

1. **`_detect_trailing_car()` — return proximity metric:**
   Refactor return type from `bool` to `tuple[bool, float]`:
   - `detected`: True if a matching contour is found.
   - `proximity`: largest matching contour area divided by total frame area, normalised
     to `[0.0, 1.0]`. Higher value = car is closer = more urgent.

2. **`_detect_police_car(front_frame) -> bool`** — new private helper:
   - Police emergency lights appear in the **upper half** of the front frame (approaching).
   - Step 1: crop upper 50% of `front_frame`.
   - Step 2: HSV mask using `POLICE_CAR_HSV_BLUE_LOWER/UPPER` from `config.py`.
   - Step 3: find contours; return `True` if any contour area exceeds
     `POLICE_CAR_MIN_AREA_RATIO × frame_area`.
   - Tune `POLICE_CAR_*` constants and contribute final values to `config.py`.

3. **Updated `detect_scene()` signature and return dict:**

```python
def detect_scene(front_frame, back_frame) -> dict
```

Returned dict — **all five keys always present**:

```python
{
    'lane_center_offset':     float,  # pixels; negative = left of centre
    'trailing_car_detected':  bool,   # unchanged from Phase 1
    'trailing_car_proximity': float,  # NEW — 0.0 (far) to 1.0 (very close)
    'brightness_low':         bool,   # unchanged from Phase 1
    'police_car_detected':    bool,   # NEW — True when police lights visible ahead
}
```

### Deliverables

- `_detect_trailing_car()` returns `(bool, float)` tuple
- `_detect_police_car()` implemented with tuned HSV constants
- `detect_scene()` returns 5-key dict with all keys always present
- Tuned `POLICE_CAR_MIN_AREA_RATIO`, `POLICE_CAR_HSV_BLUE_LOWER/UPPER` contributed to `config.py`
- Offline tests updated:
  - Screenshot with police car visible → `police_car_detected=True`
  - Three screenshots of chasing car at increasing distances → `trailing_car_proximity`
    values increase monotonically as the car gets closer
  - All Phase 1 tests (brightness, lane offset) still pass

### Interfaces

| Input | Type | Source |
|---|---|---|
| `front_frame` | `np.ndarray` (BGR) or `None` | `shared_data['latest_front_frame']` via `tasks.py` |
| `back_frame` | `np.ndarray` (BGR) or `None` | `shared_data['latest_back_frame']` via `tasks.py` |
| Police car constants | named constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| Return value | `dict` (5 keys) | `tasks.py` → `shared_data['scene_state']` → Member D |

### Dependencies

- `config.py` Phase 2 constants finalised (Member A, Sprint 1)
- No dependency on Members B or D

---

## Member D — Strategy, Events & Control

**Scope:** Implement all three Phase 2 challenge responses in the event handler, extend
the state machine with three new states and a revised priority order, and harden the
commander with steering clamping and emergency (no-tap-delay) mode.

**Files owned:** `strategy/state_machine.py`, `strategy/event_handler.py`,
`control/commander.py`

### Responsibilities

#### Sprint 0 — Preliminary (can begin during Sprint 0)

Write unit test scaffolding using mock `scene_state`, `token_detections`, and
`shared_data` dicts matching the Phase 2 contracts. No production code changes yet —
tests will be filled in during Sprint 2.

#### Sprint 2 — `strategy/state_machine.py`

1. **Extend `DriveState` enum** with three new states:

```python
class DriveState(Enum):
    CRUISE               = auto()
    LANE_CHANGE_LEFT     = auto()
    LANE_CHANGE_RIGHT    = auto()
    COLLECT_TOKEN        = auto()
    AVOID_TOKEN          = auto()
    RESPOND_EVENT        = auto()
    LOW_LIGHT_RESPONSE   = auto()   # NEW — emit acc=-1.0 once to restore light
    EMERGENCY_LANE_CHANGE = auto()  # NEW — hard lane change, no tap delay
    POLICE_COLLECT_RED   = auto()   # NEW — steer toward priority red token
```

2. **Update `update()` signature:**

```python
def update(
    token_detections: list[dict],
    scene_state: dict,
    shared_data: dict,          # Phase 2 event state snapshot (read-only)
) -> tuple[DriveState, float, float]:
    # Returns (state, steering_target, accel_target)
```

3. **New priority order** (highest to lowest):

| Priority | Condition | State | Steering | Acceleration |
|---|---|---|---|---|
| 1 | `LOW_LIGHT_RESPONSE` active | `LOW_LIGHT_RESPONSE` | `0.0` | `-1.0` (one cycle only, then set `light_restored=True`, transition to CRUISE) |
| 2 | Timed lane change / emergency in progress within hold time | `LANE_CHANGE_LEFT` / `LANE_CHANGE_RIGHT` / `EMERGENCY_LANE_CHANGE` | hold current | `1.0` |
| 3 | `police_active AND NOT police_red_collected` | `POLICE_COLLECT_RED` | steer toward nearest `priority=True` red token; if none visible, `0.0` | `1.0` |
| 4 | Chasing car detected | `LANE_CHANGE_LEFT` (count=1) or `EMERGENCY_LANE_CHANGE` (count=2) | `−1.0` or `+1.0` | `1.0` |
| 5 | Red token nearby (`center_y > TOKEN_NEAR_Y`) AND `NOT police_active` | `AVOID_TOKEN` | lane change away from token | `1.0` |
| 6 | Green token nearby (`center_y > TOKEN_NEAR_Y`) | `COLLECT_TOKEN` | steer toward token centre with deadband | `1.0` |
| 7 | Default | `CRUISE` | `0.0` | `1.0` |

4. **Add `force_state(new_state: DriveState) -> None`** alongside the existing
   `force_lane_change()`. Event handler uses this for `LOW_LIGHT_RESPONSE` and
   `EMERGENCY_LANE_CHANGE`.

#### Sprint 2 — `strategy/event_handler.py`

Replace the stub with a full implementation. Updated signature:

```python
def handle_events(
    scene_state: dict,
    shared_data: dict,       # read/write — event handler updates Phase 2 keys
    state_machine: StateMachine,
) -> None
```

Private helpers:

- **`_handle_low_brightness(shared_data, sm)`**
  - Set `shared_data['low_light_active'] = True`.
  - If `NOT shared_data['light_restored']`: call `sm.force_state(LOW_LIGHT_RESPONSE)`.
  - When `LOW_LIGHT_RESPONSE` completes (detected by `sm.state` transitioning away):
    set `shared_data['light_restored'] = True`.

- **`_handle_chasing_car(scene_state, shared_data, sm)`**
  - **Rising-edge detection** (prevents count incrementing every frame):
    - If `trailing_car_detected AND NOT chasing_car_active`:
      - Set `chasing_car_active = True`.
      - Increment `chasing_car_count`.
      - If `count == 1`: call `sm.force_lane_change('left')`.
      - If `count == 2`: call `sm.force_state(EMERGENCY_LANE_CHANGE)` (steer right for
        lane variety).
    - If `NOT trailing_car_detected AND chasing_car_active`:
      - Set `chasing_car_active = False` (falling edge — ready for next appearance).

- **`_handle_police_car(scene_state, shared_data, sm)`**
  - On first detection (`police_car_detected AND NOT police_active`):
    set `police_active = True`, `police_start_time = time.time()`.
  - While active: if event window expired (`time.time() − police_start_time > POLICE_EVENT_DURATION`):
    set `police_active = False`.
  - While active and window open: call `sm.force_state(POLICE_COLLECT_RED)` if not
    already in that state and `NOT police_red_collected`.

#### Sprint 2 — `control/commander.py`

1. **Steering clamping** (Sprint 0 fix, coordinate with Member A on ownership):
   ```python
   steering_target = max(-1.0, min(1.0, steering_target))
   ```

2. **Emergency mode parameter:**
```python
def generate_controls(
    steering_target: float,
    accel_target: float,
    emergency: bool = False,
) -> tuple[float, float]
```
   When `emergency=True`, bypass the tap delay and apply the steering value directly
   for the current cycle. Used by `EMERGENCY_LANE_CHANGE` state.

3. **Police red collection heuristic** — when `state == POLICE_COLLECT_RED` and a
   `priority=True` token is visible ahead, Member D's `update()` passes a non-zero
   `steering_target`. `generate_controls()` uses normal tap-steering for this; no
   changes needed in the commander beyond the emergency flag.

### Deliverables

- `DriveState` extended with 3 new states
- `state_machine.update()` implements all 7 priority levels correctly
- `force_state()` method added
- `event_handler.handle_events()` fully implemented (zero placeholders)
- Rising-edge chasing car count logic verified (count increments once per appearance)
- `commander.generate_controls()` updated with `emergency` parameter
- Steering clamping applied
- Unit tests passing for:
  - `LOW_LIGHT_RESPONSE` → emits `accel = -1.0` for exactly one `update()` cycle,
    then `light_restored = True` and transitions to CRUISE
  - 1st chasing car appearance → `LANE_CHANGE_LEFT`, `count = 1`
  - 2nd chasing car appearance → `EMERGENCY_LANE_CHANGE`, `count = 2`
  - Rising-edge guard → count does not increment while car is continuously visible
  - `POLICE_COLLECT_RED` active → red `priority=True` token steered toward; green and
    non-priority red tokens ignored
  - `AVOID_TOKEN` only active when `NOT police_active` (red avoidance suppressed during
    police event)
  - `emergency=True` in commander → full steering value applied without tap delay

### Interfaces

| Input | Type | Source |
|---|---|---|
| `token_detections` | `list[dict]` (with `priority` field) | `tasks.py` (from Member B) |
| `scene_state` | `dict` (5 keys) | `tasks.py` (from Member C) |
| `shared_data` | Phase 2 event state snapshot | Passed by `tasks.py`; D does not import `shared_state` |
| Timing constants | named constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| `(steering_input, acceleration_input)` | `(float, float)` | `tasks.py` → `shared_data` → control task |

### Dependencies

- `config.py` Phase 2 constants finalised (Member A, Sprint 1)
- `detect_tokens()` `priority` field schema (Member B — documented above, no code dependency)
- `detect_scene()` 5-key dict schema (Member C — documented above, no code dependency)
- Can be fully developed and unit-tested against mock data before integration

---

## Data & Control Flow

```
[Simulator]
    │ camera frames (TCP 8080, 8082)
    ▼
[camera_client.py]  ──write──▶  shared_data['latest_front_frame']  + front_frame_time
                                shared_data['latest_back_frame']   + back_frame_time
                                       │
                     stale-frame guard │ (tasks.py — skip pipeline if frame > 1s old)
                                       │ read (data_lock)
                                       ▼
              [token_detector.py]  detect_tokens(front_frame, police_mode)
              [scene_detector.py]  detect_scene(front_frame, back_frame)
                                   → 5-key dict
                                       │
                                       ▼
              [event_handler.py]   handle_events(scene_state, shared_data, sm)
                                   ├─ _handle_low_brightness()      ← Challenge 1
                                   ├─ _handle_chasing_car()         ← Challenge 2
                                   └─ _handle_police_car()          ← Challenge 3
                                       │
                                       ▼
              [state_machine.py]   sm.update(detections, scene_state, shared_data)
                                   → (state, steering_target, accel_target)
                                       │
                                       ▼
              [commander.py]       generate_controls(steer, accel, emergency)
                                   → (steering_input, acceleration_input)
                                       │
                                       │ write (data_lock)
                                       ▼
                               shared_data['steering_input']
                               shared_data['acceleration_input']
                                       │
              10% penalty applied │ if low_light_active AND NOT light_restored
              (tasks.py)          │ accel_input × 0.9
                                       │
                                       │ read (data_lock)
                                       ▼
              [control_server.py]  struct.pack('ff', steer, accel) ──▶ [Simulator]
                                              (TCP 8081)
```

---

## Phase 2 Work Parallelisation

```
Sprint 0   Member A only: rtos.py sleep clamp, tasks.py stale-frame guard, commander clamp
           Members B, C, D: write unit test scaffolding; define mock data matching contracts
           ─────────────────────────────────────────────────────────────────────────────────
Sprint 1   Member A: Extend config.py + shared_state.py → circulate constants to team
           ─────────────────────────────────────────────────────────────────────────────────
Sprint 2   Member A: Update tasks.py call signatures; frame timestamps; penalty logic
           Member B: token_detector — police_mode param + history buffer  (parallel with A)
           Member C: scene_detector — police car + proximity metric        (parallel with A)
           Member D: state_machine new states + full event_handler          (parallel with A)
                     Unit-test with mock shared_data, scene_state, detections
           ─────────────────────────────────────────────────────────────────────────────────
Sprint 3   All: Integration — wire B/C/D output into A's tasks.py; full pipeline test
           Tune: police HSV bounds (Member C), urgency thresholds (Member D),
                 penalty multiplier (Member A)
           Full 60-second simulator run with all 3 challenges active
```

**`config.py` is the only shared mutable file.** Any constant addition must be communicated
before committing to avoid merge conflicts.

---

## Verification Checklist

**Sprint 0 — Bug Fixes**
- [ ] `python main.py` runs without `ValueError` from negative sleep time
- [ ] Overrun warning printed to console when a task exceeds its period
- [ ] Commander output always within `[−1.0, 1.0]` (verified via debug print)
- [ ] Stale-frame guard: disconnect a camera mid-run → system holds last output, no crash

**Challenge 1 — Low Light**
- [ ] `low_light_active` set to `True` on brightness drop
- [ ] `acceleration_input = -1.0` sent exactly once (one cycle)
- [ ] Subsequent cycles resume normal acceleration
- [ ] `acceleration_input × 0.9` applied while `low_light_active AND NOT light_restored`
- [ ] Event occurs within first 10 seconds (verified by game timer)

**Challenge 2 — Chasing Car**
- [ ] `chasing_car_count` increments to 1 on first appearance only (rising-edge guard)
- [ ] First appearance triggers `LANE_CHANGE_LEFT`
- [ ] `chasing_car_count` increments to 2 on second appearance only
- [ ] Second appearance triggers `EMERGENCY_LANE_CHANGE`
- [ ] Both avoidances completed within their respective deadlines (10s / 3s)

**Challenge 3 — Police Car**
- [ ] `police_active` set to `True` on police car visual detection
- [ ] `POLICE_COLLECT_RED` state activates and overrides `AVOID_TOKEN` for red tokens
- [ ] Red token with `priority=True` collected within 10-second window
- [ ] Car does not collide with police car
- [ ] `police_active` resets to `False` after event window expires

**Integration**
- [ ] All unit tests pass (all 7 state machine priority scenarios)
- [ ] Full 60-second run completes without crash or `ValueError`
- [ ] Distance score is equal to or higher than Phase 1 baseline on a clean run

---

## Scope Decisions

| Decision | Rationale |
|---|---|
| Police car detected via HSV on front camera | Consistent with existing HSV-first architecture; avoids ML overhead within 5ms task budget |
| Low Light restore is a one-shot `acc = -1.0` | Rules state "send ... to restore" — one restore action suffices; continuous reverse would penalise distance |
| Rising-edge counting for chasing car | Prevents `chasing_car_count` incrementing every frame while the car is continuously visible |
| `shared_data` carries all Phase 2 event state | Single source of truth; avoids circular imports between strategy and perception |
| `tasks.py` injects `shared_data` snapshot into strategy | Decouples strategy from global state; consistent with Phase 1 ownership model |
| Red avoidance suppressed during `POLICE_COLLECT_RED` | Rules require collecting red during police event; normal avoidance logic would contradict this |
| Phase 2 source in `Hack2Drive_2026-RTSE_Phase_1_V2.5/` is a different game | Speed Trials 2D rules are extended independently; that source is not integrated |
| No new files added | All changes extend existing modules, preserving Phase 1 ownership boundaries and minimising merge conflicts |
