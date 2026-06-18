# Speed Trials 2D — Phase 3 Implementation Plan

*Real-Time and Concurrent Software Development — Faculty of Computing, UTM*

---

## Overview

Phase 3 is the **final game version**. It extends Phase 2 with one new event, a new win
condition, and a 3x longer game. All Phase 1/2 code remains — Phase 3 adds to it.

**New rules:**
- Game duration extended from 60s to **180 seconds**.
- New event: **Golden Lane** — text flashes a lane number (1–3). For the next 5 seconds,
  every token in that lane is green. The event is *passed* by being physically on that lane
  at the end of the 5-second window.
- New win condition: **Tactical** — achieved when `green_collected − red_collected ≥ 60`
  AND at least one instance of every event type has been passed.
- Events rotate every 60 seconds with the following fixed schedule per cycle:

  | Event | Timing within 60s cycle |
  |---|---|
  | Darkness | 0–30s (random onset) |
  | Police Car | 30–50s (random onset) |
  | Chasing Car A | 0–30s (random onset) |
  | Chasing Car B | 50s (fixed) |
  | Golden Lane | 0–55s (random onset) |

- **Win priority on game day:**
  1. Tactical win (highest priority)
  2. Distance traveled at 180 seconds

**Goal:** Maximize the chance of Tactical win while maintaining a competitive distance score
as a fallback.

---

## Phase 1/2 Code Improvements (Sprint 0 — address before Sprint 2)

These are bugs and design weaknesses identified in the existing codebase. Member A owns
items 1 and 6; Member B owns items 2–3; Member C owns item 4; Member D owns item 5.

| # | Issue | File | Fix |
|---|---|---|---|
| 1 | `tasks.py` exception handler prints the error but does not label which pipeline step failed | `core/tasks.py` | Wrap each pipeline step in its own labelled try/except |
| 2 | `detect_tokens` stability filter uses `else: stable = detections` on first call — skips filter, allows false positives at startup | `perception/token_detector.py` | Initialize `_prev_detections = None`; warm-up cycle emits all detections without filtering |
| 3 | `_extract()` has no edge-column filter; background artifacts near extreme left/right edges generate false detections | `perception/token_detector.py` | Add `if cx < frame_w * 0.08 or cx > frame_w * 0.92: continue` using runtime `frame.shape[1]` |
| 4 | `_detect_police_car` uses full `frame_area` for contour threshold but operates on the upper-half crop (50% of frame) | `perception/scene_detector.py` | Use `upper_half.shape[0] * upper_half.shape[1]` as the reference area |
| 5 | `chasing_car_a_passed` / `chasing_car_b_passed` never set — Tactical win cannot complete | `strategy/event_handler.py` | Set flags after lane change is forced (see Member D section) |
| 6 | `trailing_car_proximity` float from scene_detector is unused — no urgency grading implemented | `strategy/event_handler.py` | Use proximity to scale emergency trigger: fire `EMERGENCY_LANE_CHANGE` at proximity > 0.20 |

---

## Project Structure

The file layout is **unchanged**. All Phase 3 changes extend existing files.

```
RTSE_Phase_1_V1.0/
├── main.py                    ← no changes required
├── config.py                  ← Member A  — Phase 3 constants added
│
├── core/
│   ├── rtos.py                ← no changes required (do not modify)
│   ├── shared_state.py        ← Member A  — Phase 3 keys added
│   └── tasks.py               ← Member A  — token collection counting; tactical win check; bug fix
│
├── networking/
│   ├── camera_client.py       ← no changes required
│   └── control_server.py      ← no changes required
│
├── perception/
│   ├── token_detector.py      ← Member B  — golden lane annotation; collection detection; bug fixes
│   └── scene_detector.py      ← Member C  — golden lane detection; current lane estimation; bug fix
│
├── strategy/
│   ├── state_machine.py       ← Member D  — GOLDEN_LANE_NAVIGATE state; revised priority order
│   └── event_handler.py       ← Member D  — _handle_golden_lane(); passage flags; proximity trigger
│
├── control/
│   └── commander.py           ← no changes required
│
└── tests/
    └── test_token_detector.py ← Member B  — extended with Phase 3 test cases
```

---

## Shared State Contract (Phase 3)

`shared_state.py` carries **all** inter-task state. All reads and writes must be
protected by `data_lock`. Only `tasks.py` touches `shared_data` directly.

```python
shared_data = {
    # ── Existing keys (Phase 1 + Phase 2 — unchanged) ────────────────────────
    'latest_front_frame':   None,
    'latest_back_frame':    None,
    'token_detections':     [],
    'scene_state':          None,
    'steering_input':       0.0,
    'acceleration_input':   0.0,
    'front_frame_time':     None,
    'back_frame_time':      None,
    'game_start_time':      None,
    'low_light_active':     False,
    'light_restored':       False,
    'chasing_car_count':    0,
    'chasing_car_active':   False,
    'police_active':        False,
    'police_start_time':    None,
    'police_red_collected': False,

    # ── Phase 3: Golden Lane event ────────────────────────────────────────────
    # Written by event_handler; read by state_machine and tasks.py
    'golden_lane_active':     False,  # bool — True during 5-second event window
    'golden_lane_number':     None,   # int (1–3) | None — target lane
    'golden_lane_start_time': None,   # float | None — time.time() when event started
    'golden_lane_passed':     False,  # bool — True once car was on target lane at window end

    # ── Phase 3: Token score tracking ────────────────────────────────────────
    # Written by tasks.py after calling get_recent_collections()
    'green_collected': 0,   # int — cumulative green tokens collected this run
    'red_collected':   0,   # int — cumulative red tokens collected (penalised)
    'net_token_score': 0,   # int — green_collected − red_collected (live)

    # ── Phase 3: Event passage flags ─────────────────────────────────────────
    # Written by event_handler when each event is successfully handled
    'darkness_passed':      False,  # bool — True after darkness restored (light_restored)
    'police_passed':        False,  # bool — True after red token collected during police event
    'chasing_car_a_passed': False,  # bool — True after 1st chasing car successfully avoided
    'chasing_car_b_passed': False,  # bool — True after 2nd chasing car successfully avoided

    # ── Phase 3: Tactical win ─────────────────────────────────────────────────
    # Written by tasks.py once all conditions are satisfied
    'tactical_win_achieved': False,  # bool — True when all 5 events passed AND net_score >= 60
}
```

---

## Sprint 0 — Prep (Member A leads; 2–4 hours)

**Goal:** Distribute updated `config.py` and `shared_state.py` to team before Sprint 2 begins.
No other members start Sprint 2 work until Sprint 0 is merged.

**Member A actions:**
1. Add Phase 3 constants to `config.py` (see Member A section below).
2. Add Phase 3 keys to `shared_state.py` (see Shared State Contract above).
3. Apply bug fix 1 (labelled exception logging in `tasks.py`).

**Members B, C, D actions (during Sprint 0):**
- Apply their respective Sprint 0 bug fixes.
- Write unit test scaffolding using mock data matching the Phase 3 contracts documented
  in this plan. No production logic yet — tests run against stubs.

---

## Sprint 1 — Foundation (parallel; 2–4 hours)

**Member A:** Update `tasks.py` call signatures to match Phase 3 interfaces (see Sprint 2 below).

**Members B, C, D:** Verify that Sprint 0 constants and shared state keys are visible and
correct their imports. No new logic yet — just imports and type stubs.

---

## Sprint 2 — Phase 3 Core Implementation (parallel; 20–30 hours)

This is the primary implementation sprint. All members work in parallel on their owned
modules. The only shared file is `config.py` — co-ordinate constants before committing.

---

### Member A — Infrastructure & Integration

**Scope:** `config.py`, `core/shared_state.py`, `core/tasks.py`

#### `config.py` — Phase 3 constants to add

```python
# ---- Game Duration ----
GAME_DURATION: float = 180.0           # seconds (Phase 3: 3 minutes)

# ---- Golden Lane Event ----
GOLDEN_LANE_DURATION: float = 5.0     # seconds the golden lane window is open
NUM_LANES: int = 3                    # number of lanes in the track
# Fractions of frame width defining lane boundaries: [0, lane1/2, lane2/3, 1]
LANE_BOUNDARY_FRACTIONS = (0.0, 0.333, 0.667, 1.0)

# Golden lane detection tuning (set initial values; Member C tunes against footage)
GOLDEN_LANE_HUD_SPIKE_THRESHOLD: float = 30.0   # brightness delta above rolling baseline
GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD: int = 500  # min green pixels in a lane segment

# ---- Tactical Win ----
TACTICAL_WIN_NET_SCORE: int = 60      # net green tokens required (green - red)

# ---- Token Collection Detection ----
# A token that was visible in the previous frame with center_y > COLLECTION_NEAR_Y
# and area > COLLECTION_PROXIMITY_AREA and is now absent is assumed collected.
COLLECTION_NEAR_Y: int = 300         # y-pixel threshold (tune against live footage)
COLLECTION_PROXIMITY_AREA: int = 800 # minimum contour area to count as "close"

# ---- Event Rotation Timing (seconds within each 60s cycle — informational) ----
DARKNESS_WINDOW_END: float      = 30.0
POLICE_WINDOW_START: float      = 30.0
POLICE_WINDOW_END: float        = 50.0
CHASING_CAR_A_WINDOW_END: float = 30.0
CHASING_CAR_B_FIXED_TIME: float = 50.0   # Chasing Car B always at 50s in cycle
GOLDEN_LANE_WINDOW_END: float   = 55.0
```

#### `core/tasks.py` — Processing pipeline updates

1. **Labelled exception logging** (Sprint 0 bug fix): Wrap each pipeline step in its own
   labelled try/except so the failing step is identifiable:
   ```python
   try:
       token_detections = detect_tokens(...)
   except Exception as exc:
       print(f"[processing_task] detect_tokens error: {exc}")

   try:
       collected = get_recent_collections()
   except Exception as exc:
       print(f"[processing_task] get_recent_collections error: {exc}")
   # ... and so on for each step
   ```

2. **Extend `phase3_snapshot`** to include all Phase 3 keys:
   ```python
   phase3_snapshot = {
       ...  # existing Phase 2 keys
       'golden_lane_active':  shared_data.get('golden_lane_active', False),
       'golden_lane_number':  shared_data.get('golden_lane_number'),
       'golden_lane_passed':  shared_data.get('golden_lane_passed', False),
       'green_collected':     shared_data.get('green_collected', 0),
       'red_collected':       shared_data.get('red_collected', 0),
       'net_token_score':     shared_data.get('net_token_score', 0),
   }
   ```

3. **Pass golden lane args into `detect_tokens()`**:
   ```python
   token_detections = detect_tokens(
       front_frame,
       police_mode=phase3_snapshot['police_active'],
       golden_lane_active=phase3_snapshot['golden_lane_active'],
       golden_lane_number=phase3_snapshot['golden_lane_number'],
   )
   ```

4. **Token collection counting** (after `detect_tokens()` returns):
   ```python
   collected = get_recent_collections()
   with data_lock:
       for token_type in collected:
           if token_type == 'green':
               shared_data['green_collected'] += 1
           elif token_type == 'red':
               shared_data['red_collected'] += 1
       shared_data['net_token_score'] = (
           shared_data['green_collected'] - shared_data['red_collected']
       )
   ```

5. **Tactical win check** (at end of `processing_task()`, under `data_lock`):
   ```python
   with data_lock:
       if not shared_data['tactical_win_achieved']:
           all_events_passed = all([
               shared_data['darkness_passed'],
               shared_data['police_passed'],
               shared_data['chasing_car_a_passed'],
               shared_data['chasing_car_b_passed'],
               shared_data['golden_lane_passed'],
           ])
           if all_events_passed and shared_data['net_token_score'] >= TACTICAL_WIN_NET_SCORE:
               shared_data['tactical_win_achieved'] = True
               print("[TACTICAL WIN ACHIEVED]")
   ```

#### Deliverables

- All Phase 3 constants in `config.py` circulated to team at Sprint 0 merge
- `shared_state.py` updated and documented
- `tasks.py` updated call signatures matching B/C/D interfaces
- Token collection counting verified via debug print
- Tactical win check fires correctly in unit test with mocked shared_data

#### Interfaces Exposed

| Consumed by | Symbol | Contract |
|---|---|---|
| Members B, C, D | `config.py` Phase 3 constants | All named constants available at import |
| Member B | `golden_lane_active`, `golden_lane_number` | Passed as args to `detect_tokens()` by `tasks.py` |
| Member C | `front_frame`, `back_frame` | `np.ndarray` (BGR) or `None` |
| Member D | Phase 3 keys snapshot | Passed by `tasks.py`; D does not import `shared_state` directly |

#### Dependencies

None — Member A defines all contracts others depend on.

---

### Member B — Token Perception

**Scope:** `perception/token_detector.py`, `tests/test_token_detector.py`

#### Sprint 0 bug fixes (apply first)

1. **Stability filter warm-up fix**: Change `_prev_detections = []` to
   `_prev_detections = None`. Update the filter block:
   ```python
   if _prev_detections is None:
       # Warm-up cycle: accept all detections without filtering
       stable = detections
   elif _prev_detections:
       # 2-frame stability filter (existing logic)
       for d in detections:
           for p in _prev_detections:
               if (d["type"] == p["type"]
                       and abs(d["center"][0] - p["center"][0]) < 40
                       and abs(d["center"][1] - p["center"][1]) < 40):
                   stable.append(d)
                   break
   else:
       stable = detections
   _prev_detections = detections
   ```

2. **Edge-column filter**: Inside `_extract()`, after computing `cx`, add:
   ```python
   frame_h, frame_w = mask.shape[:2]
   if cx < frame_w * 0.08 or cx > frame_w * 0.92:
       continue
   ```
   This eliminates background artifacts at frame edges using runtime frame dimensions.

#### Sprint 2 — Phase 3 features

1. **Golden lane annotation** — extend `detect_tokens()` signature:
   ```python
   def detect_tokens(
       frame: np.ndarray,
       police_mode: bool = False,
       golden_lane_active: bool = False,
       golden_lane_number: int | None = None,
   ) -> list[dict]
   ```
   When `golden_lane_active=True` and `golden_lane_number` is provided:
   - Compute the x-pixel range for the golden lane using `frame.shape[1]`
     and `LANE_BOUNDARY_FRACTIONS`.
   - For every detection, set `'in_golden_lane': bool` (True if `cx` falls within
     that lane's x-pixel range).
   - When `golden_lane_active=False`, set `'in_golden_lane': False` for all detections.

2. **Token collection detection** — new public function:
   ```python
   def get_recent_collections() -> list[str]
   ```
   - Module-level `_collected_events: list[str]` is populated inside `detect_tokens()`
     by comparing current detections against `_prev_detections`.
   - A token is considered **collected** if:
     - It appeared in `_prev_detections` with `center_y > COLLECTION_NEAR_Y`
       AND `area > COLLECTION_PROXIMITY_AREA`.
     - It does **not** appear in the current detections within a 50-pixel radius of the
       same type.
   - `get_recent_collections()` returns `_collected_events` and clears it.
   - Called by `tasks.py` immediately after `detect_tokens()` returns.

3. **Updated detection dict contract**:
   ```python
   {
       'type':          'green' | 'red' | 'yellow',
       'center':        (int, int),
       'area':          float,
       'bbox':          (int, int, int, int),
       'priority':      bool,          # True for red tokens in police_mode
       'in_golden_lane': bool,         # NEW — True if token is in the golden lane
   }
   ```

#### Deliverables

- `detect_tokens()` accepts `golden_lane_active` / `golden_lane_number` params
- `'in_golden_lane'` field present in every detection dict
- `get_recent_collections()` returns correct type list for collected tokens
- Stability filter warm-up fix applied (no false positives on first call)
- Edge-column filter applied (no edge artifacts)
- Updated unit tests in `test_token_detector.py`:
  - `golden_lane_active=True`, `golden_lane_number=2`, token in lane 2 → `in_golden_lane=True`
  - `golden_lane_active=True`, `golden_lane_number=2`, token in lane 1 → `in_golden_lane=False`
  - Token with large area and high `center_y` in prev frame disappears → returned by `get_recent_collections()`
  - Stability filter warm-up: frame 1 emits all detections; frame 2 applies filter

#### Interfaces

| Input | Type | Source |
|---|---|---|
| `frame` | `np.ndarray` (BGR) | `shared_data['latest_front_frame']` via `tasks.py` |
| `police_mode` | `bool` | `shared_data['police_active']` injected by `tasks.py` |
| `golden_lane_active` | `bool` | `shared_data['golden_lane_active']` injected by `tasks.py` |
| `golden_lane_number` | `int \| None` | `shared_data['golden_lane_number']` injected by `tasks.py` |
| HSV + collection constants | named constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| Return value | `list[dict]` (with `in_golden_lane`) | `tasks.py` → `shared_data['token_detections']` → Member D |
| `get_recent_collections()` | `list[str]` | `tasks.py` → score counters in `shared_data` |

#### Dependencies

- `config.py` Phase 3 constants (`LANE_BOUNDARY_FRACTIONS`, `COLLECTION_NEAR_Y`,
  `COLLECTION_PROXIMITY_AREA`) finalised by Member A (Sprint 0)
- No dependency on Members C or D

---

### Member C — Scene & Event Perception

**Scope:** `perception/scene_detector.py`

#### Sprint 0 bug fix (apply first)

**Police car area bug**: In `_detect_police_car()`, replace:
```python
if area >= POLICE_CAR_MIN_AREA_RATIO * frame_area:
```
with:
```python
upper_area = upper_half.shape[0] * upper_half.shape[1]
if area >= POLICE_CAR_MIN_AREA_RATIO * upper_area:
```
This corrects the contour threshold to use the cropped region's area, not the full frame.

#### Sprint 2 — Phase 3 features

1. **`_detect_golden_lane_event(front_frame) -> tuple[bool, int | None]`** — new private helper.

   **Strategy (two-stage):**

   Stage 1 — Event trigger detection (HUD flash):
   - Crop the top 15% of `front_frame` (HUD / text area).
   - Compute `mean_brightness = np.mean(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY))`.
   - Maintain a module-level rolling baseline: `deque` of the last 10 HUD brightness values.
   - If `mean_brightness > baseline_mean + GOLDEN_LANE_HUD_SPIKE_THRESHOLD`, a flash
     is occurring — event is potentially active. Otherwise: `return (False, None)`.

   Stage 2 — Lane number identification (token density):
   - Divide the front frame vertically into `NUM_LANES` equal segments using
     `LANE_BOUNDARY_FRACTIONS` × `frame.shape[1]`.
   - For each segment, count green-channel pixels using the green HSV mask from `config.py`.
   - The segment with the highest green pixel count that also exceeds
     `GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD` is the golden lane.
   - Return `(True, lane_number)` if both stages confirm; `(False, None)` otherwise.

2. **`_estimate_current_lane(lane_center_offset, frame_width) -> int`** — new private helper.
   - Compute `car_x = (frame_width / 2.0) + lane_center_offset`.
   - Map `car_x` to a lane number using `LANE_BOUNDARY_FRACTIONS`:
     - `car_x < frame_width × 0.333` → lane 1
     - `car_x < frame_width × 0.667` → lane 2
     - else → lane 3
   - Return `int` lane number (1–3).

3. **Updated `detect_scene()` return dict** — all 7 keys always present:
   ```python
   {
       'lane_center_offset':     float,
       'trailing_car_detected':  bool,
       'trailing_car_proximity': float,
       'brightness_low':         bool,
       'police_car_detected':    bool,
       'golden_lane_detected':   bool,      # NEW — HUD flash + density confirms event
       'golden_lane_number':     int | None, # NEW — lane 1–3 or None
       'current_lane':           int,        # NEW — lane the car is currently on (1–3)
   }
   ```
   Call order in `detect_scene()`:
   ```python
   if front_frame is not None:
       offset = _estimate_lane_offset(front_frame)
       result['lane_center_offset']   = offset
       result['current_lane']         = _estimate_current_lane(offset, front_frame.shape[1])
       result['brightness_low']       = _check_low_brightness(front_frame)
       result['police_car_detected']  = _detect_police_car(front_frame)
       detected, lane_num             = _detect_golden_lane_event(front_frame)
       result['golden_lane_detected'] = detected
       result['golden_lane_number']   = lane_num
   ```

#### Deliverables

- `_detect_golden_lane_event()` triggers correctly on simulator screenshots with active event
- `_estimate_current_lane()` returns correct lane for simulated `lane_center_offset` values
- All 7 keys present in every `detect_scene()` return dict (safe defaults when frames are None)
- Police car area bug fix applied and verified (smaller contours no longer false-positive)
- Tuned `GOLDEN_LANE_HUD_SPIKE_THRESHOLD` and `GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD`
  contributed to `config.py`
- Offline tests:
  - Screenshot during golden lane event → `golden_lane_detected=True`, correct `golden_lane_number`
  - Screenshot outside event → `golden_lane_detected=False`
  - Three simulated offsets → `current_lane` values 1, 2, 3 returned correctly
  - All Phase 2 tests (brightness, trailing car, police) still pass

#### Interfaces

| Input | Type | Source |
|---|---|---|
| `front_frame` | `np.ndarray` (BGR) or `None` | `shared_data['latest_front_frame']` via `tasks.py` |
| `back_frame` | `np.ndarray` (BGR) or `None` | `shared_data['latest_back_frame']` via `tasks.py` |
| HSV bounds, lane/golden constants | named constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| Return dict (7 keys) | `dict` | `tasks.py` → `shared_data['scene_state']` → Member D |

#### Dependencies

- `config.py` Phase 3 constants (`LANE_BOUNDARY_FRACTIONS`, `NUM_LANES`,
  `GOLDEN_LANE_HUD_SPIKE_THRESHOLD`, `GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD`)
  finalised by Member A (Sprint 0)
- No dependency on Members B or D

---

### Member D — Strategy, Events & Control

**Scope:** `strategy/state_machine.py`, `strategy/event_handler.py`

#### Sprint 0 bug fixes (apply first)

1. **Passage flags for Chasing Car events**: In `_handle_chasing_car()`, set the
   corresponding flag immediately after forcing the transition:
   ```python
   if shared_data['chasing_car_count'] == 1:
       sm.force_lane_change('left')
       shared_data['chasing_car_a_passed'] = True
   elif shared_data['chasing_car_count'] >= 2:
       sm.force_state(DriveState.EMERGENCY_LANE_CHANGE)
       shared_data['chasing_car_b_passed'] = True
   ```

2. **Proximity-based emergency trigger**: In `_handle_chasing_car()`, also fire
   `EMERGENCY_LANE_CHANGE` when the car is very close, regardless of count:
   ```python
   elif (shared_data['chasing_car_count'] >= 2
         or scene_state.get('trailing_car_proximity', 0.0) > 0.20):
       sm.force_state(DriveState.EMERGENCY_LANE_CHANGE)
       shared_data['chasing_car_b_passed'] = True
   ```

3. **Passage flags for Darkness and Police**: Add flag-setting to existing handlers:
   - In `_handle_low_brightness()`: when `light_restored` is True and `darkness_passed`
     is not yet set, set `shared_data['darkness_passed'] = True`.
   - In `_handle_police_car()`: when `police_red_collected` becomes True and `police_passed`
     is not yet set, set `shared_data['police_passed'] = True`.

#### Sprint 2 — `strategy/state_machine.py`

1. **Extend `DriveState` enum** with one new state:
   ```python
   GOLDEN_LANE_NAVIGATE = auto()  # NEW — steer toward golden lane; hold until arrived
   ```

2. **Read `current_lane` from `scene_state`** inside `update()`:
   ```python
   current_lane = scene_state.get('current_lane', 2) if scene_state else 2
   ```

3. **Updated priority order** — Golden Lane inserted at Priority 3 (above Police):

   | Priority | Condition | State | Steering | Acceleration |
   |---|---|---|---|---|
   | 1 | `LOW_LIGHT_RESPONSE` active | `LOW_LIGHT_RESPONSE` | `0.0` | `-1.0` (one cycle, then CRUISE) |
   | 2 | Timed lane change / emergency / avoid within hold time | current state | hold | `1.0` |
   | **3** | **`golden_lane_active AND NOT golden_lane_passed`** | **`GOLDEN_LANE_NAVIGATE`** | **steer toward `golden_lane_number` from `current_lane`** | **`1.0`** |
   | 4 | `police_active AND NOT police_red_collected` | `POLICE_COLLECT_RED` | toward priority red | `1.0` |
   | 5 | Chasing car (held at Priority 2 once forced by event_handler) | `LANE_CHANGE_LEFT` / `EMERGENCY_LANE_CHANGE` | `−1.0` / `+1.0` | `1.0` |
   | 6 | Red token nearby AND `NOT police_active` | `AVOID_TOKEN` | away from token | `1.0` |
   | 7 | Green token nearby | `COLLECT_TOKEN` | toward token centre (prefers `in_golden_lane=True`) | `1.0` |
   | 8 | Default | `CRUISE` | `0.0` | `1.0` |

4. **GOLDEN_LANE_NAVIGATE implementation** (insert at Priority 3 in `update()`):
   ```python
   if shared_data.get('golden_lane_active') and not shared_data.get('golden_lane_passed'):
       target_lane = shared_data.get('golden_lane_number')
       if target_lane is not None and target_lane != current_lane:
           direction = -1.0 if target_lane < current_lane else 1.0
           self._transition(DriveState.GOLDEN_LANE_NAVIGATE)
           return (DriveState.GOLDEN_LANE_NAVIGATE, direction, 1.0)
       else:
           # Already on target lane — cruise in position
           self._transition(DriveState.CRUISE)
           return (DriveState.CRUISE, 0.0, 1.0)
   ```

5. **Green token preference in golden lane** (Priority 7): Before selecting the target
   green token, prefer tokens inside the golden lane:
   ```python
   golden_greens = [t for t in green_tokens if t.get('in_golden_lane')]
   target_greens = golden_greens if golden_greens else green_tokens
   green_token = max(target_greens, key=lambda t: t.get('area', 0))
   ```

#### Sprint 2 — `strategy/event_handler.py`

1. **New `_handle_golden_lane()` private helper**:
   ```python
   def _handle_golden_lane(scene_state: dict, shared_data: dict, sm: StateMachine) -> None:
   ```
   - **Rising edge** (`golden_lane_detected AND NOT golden_lane_active`):
     - Set `golden_lane_active = True`.
     - Set `golden_lane_start_time = time.time()`.
     - Set `golden_lane_number` from `scene_state['golden_lane_number']`.
     - Call `sm.force_state(DriveState.GOLDEN_LANE_NAVIGATE)` immediately.
   - **While active**: Check elapsed = `time.time() - golden_lane_start_time`.
     - If elapsed < `GOLDEN_LANE_DURATION`: continue (state machine handles navigation).
     - If elapsed >= `GOLDEN_LANE_DURATION` (window closes):
       - If `scene_state['current_lane'] == shared_data['golden_lane_number']`:
         set `golden_lane_passed = True`; print `"[GOLDEN LANE PASSED]"`.
       - Else: print `"[GOLDEN LANE MISSED]"`.
       - Set `golden_lane_active = False`.
   - **Not active**: no-op.

2. **Import and call `_handle_golden_lane()` in `handle_events()`**:
   ```python
   def handle_events(scene_state, shared_data, state_machine):
       if scene_state is None:
           return
       if scene_state.get('brightness_low', False):
           _handle_low_brightness(shared_data, state_machine)
       _handle_chasing_car(scene_state, shared_data, state_machine)
       _handle_police_car(scene_state, shared_data, state_machine)
       _handle_golden_lane(scene_state, shared_data, state_machine)   # NEW
   ```

3. **`_handle_low_brightness()` — add `darkness_passed` flag**:
   ```python
   if shared_data.get('light_restored') and not shared_data.get('darkness_passed'):
       shared_data['darkness_passed'] = True
       print("[DARKNESS EVENT PASSED]")
   ```
   Run this check unconditionally at the start of `_handle_low_brightness()`, before
   the `force_state` call.

4. **`_handle_police_car()` — add `police_passed` flag**:
   ```python
   if shared_data.get('police_red_collected') and not shared_data.get('police_passed'):
       shared_data['police_passed'] = True
       print("[POLICE EVENT PASSED]")
   ```

#### Deliverables

- `DriveState.GOLDEN_LANE_NAVIGATE` state added and working
- `update()` correctly navigates to the golden lane when active; cruises when already there
- Green token selection prefers `in_golden_lane=True` tokens during `COLLECT_TOKEN`
- `handle_events()` calls all 4 helpers including `_handle_golden_lane()`
- `_handle_golden_lane()` opens/closes the window and sets `golden_lane_passed` correctly
- All 5 passage flags set correctly during integration
- Sprint 0 proximity-based emergency trigger and passage flags implemented
- Unit tests passing for:
  - `golden_lane_active=True`, car in lane 1, target=lane 3 → `GOLDEN_LANE_NAVIGATE`, steer=+1.0
  - `golden_lane_active=True`, car on target lane → `CRUISE`, steer=0.0
  - Window expires with car on correct lane → `golden_lane_passed=True`
  - Window expires with car on wrong lane → `golden_lane_passed=False`
  - 1st chasing car → `chasing_car_a_passed=True` immediately on transition
  - 2nd chasing car → `chasing_car_b_passed=True`
  - Darkness restored → `darkness_passed=True`
  - Police red collected → `police_passed=True`
  - All 5 flags True AND net_score >= 60 → `tactical_win_achieved=True` (via tasks.py)

#### Interfaces

| Input | Type | Source |
|---|---|---|
| `token_detections` | `list[dict]` (with `priority`, `in_golden_lane`) | `tasks.py` (from Member B) |
| `scene_state` | `dict` (7 keys) | `tasks.py` (from Member C) |
| `shared_data` | Phase 3 event state | Passed by `tasks.py`; D does not import `shared_state` directly |
| Timing constants | named constants | `config.py` |

| Output | Type | Consumer |
|---|---|---|
| `(steering_input, acceleration_input)` | `(float, float)` | `tasks.py` → `shared_data` → control task |

#### Dependencies

- `config.py` Phase 3 constants (`GOLDEN_LANE_DURATION`, `TACTICAL_WIN_NET_SCORE`)
  finalised by Member A (Sprint 0)
- `detect_tokens()` `in_golden_lane` field schema (Member B — documented above, no code dependency)
- `detect_scene()` 7-key dict schema with `current_lane`, `golden_lane_detected` (Member C)
- Can be fully unit-tested against mock data before integration

---

## Data & Control Flow (Phase 3)

```
[Simulator]
    │ camera frames (TCP 8080, 8082)
    ▼
[camera_client.py]  ──write──▶  shared_data['latest_front_frame'] + front_frame_time
                                shared_data['latest_back_frame']  + back_frame_time
                                       │
                     stale-frame guard │ (tasks.py — hold last output if frame > 1s old)
                                       │
                                       ▼
    [token_detector.py]   detect_tokens(front_frame, police_mode,
                                        golden_lane_active, golden_lane_number)
                          → list[dict] with 'priority' and 'in_golden_lane' fields

    [token_detector.py]   get_recent_collections()
                          → list[str]  ──write──▶  shared_data['green_collected']
                                                    shared_data['red_collected']
                                                    shared_data['net_token_score']

    [scene_detector.py]   detect_scene(front_frame, back_frame)
                          → 7-key dict including 'golden_lane_detected',
                            'golden_lane_number', 'current_lane',
                            'trailing_car_proximity'
                                       │
                                       ▼
    [event_handler.py]    handle_events(scene_state, shared_data, sm)
                          ├─ _handle_low_brightness()    ← Darkness + darkness_passed
                          ├─ _handle_chasing_car()       ← ChasingCar A/B + passage flags
                          ├─ _handle_police_car()        ← Police + police_passed
                          └─ _handle_golden_lane()       ← Golden Lane + golden_lane_passed
                                       │
                                       ▼
    [state_machine.py]    sm.update(detections, scene_state, shared_data)
                          → (state, steering_target, accel_target)
                          Priority 3: GOLDEN_LANE_NAVIGATE (new)
                          Priority 7: prefers in_golden_lane tokens in COLLECT_TOKEN
                                       │
                                       ▼
    [commander.py]        generate_controls(steer, accel, emergency)
                          → (steering_input, acceleration_input)   (unchanged)
                                       │
             tasks.py: tactical win check each cycle (all 5 flags + net_score >= 60)
             tasks.py: 10% penalty if low_light_active AND NOT light_restored
                                       │
                                       ▼
    [control_server.py]   struct.pack('ff', steer, accel) ──▶ [Simulator] (TCP 8081)
```

---

## Phase 3 Work Parallelisation

```
Sprint 0   Member A: config.py Phase 3 constants; shared_state.py Phase 3 keys; tasks.py bug fix
           Member B: stability filter warm-up fix; edge-column filter in token_detector.py
           Member C: police car area bug fix in scene_detector.py
           Member D: passage flags + proximity trigger in event_handler.py
           ALL: write unit test scaffolding with Phase 3 mock data
           ─────────────────────────────────────────────────────────────────────────────
Sprint 1   Member A: update tasks.py call signatures (golden lane args, collection call)
           Members B, C, D: confirm config constants visible; no new logic yet
           ─────────────────────────────────────────────────────────────────────────────
Sprint 2   Member A: token collection counting; tactical win check in tasks.py   (parallel)
           Member B: detect_tokens golden_lane params; get_recent_collections()  (parallel)
           Member C: _detect_golden_lane_event(); _estimate_current_lane()       (parallel)
           Member D: GOLDEN_LANE_NAVIGATE state; _handle_golden_lane()           (parallel)
           ─────────────────────────────────────────────────────────────────────────────
Sprint 3   All: Integration — wire B/C/D outputs into A's tasks.py; run full pipeline
           Tune: GOLDEN_LANE_HUD_SPIKE_THRESHOLD, COLLECTION_NEAR_Y, LANE_CHANGE_HOLD_TIME
           Full 3-minute simulator run with all 5 events active
           Verify Tactical win fires correctly; verify distance score ≥ Phase 2 baseline
```

**`config.py` is the only shared mutable file.** Any constant addition must be
communicated and agreed before committing to avoid merge conflicts.

---

## Verification Checklist

**Sprint 0 — Bug Fixes**
- [ ] Stability filter warm-up: first call emits all detections; second call applies filter
- [ ] Edge-column filter: no false-positive detections at frame edges in offline test
- [ ] Police car area fix: smaller blue contours no longer trigger false-positive
- [ ] Passage flags: `darkness_passed`, `police_passed`, `chasing_car_a_passed`,
  `chasing_car_b_passed` all set correctly via unit tests with mocked data

**Sprint 2 — Golden Lane**
- [ ] `scene_detector` returns `golden_lane_detected=True` when HUD flashes in screenshot
- [ ] `scene_detector` returns correct `golden_lane_number` (1, 2, or 3)
- [ ] `scene_detector` returns correct `current_lane` from simulated lane offsets
- [ ] `token_detector` returns `in_golden_lane=True` only for tokens in the golden lane's x-range
- [ ] State machine transitions to `GOLDEN_LANE_NAVIGATE` and steers in the correct direction
- [ ] State machine returns `CRUISE` when already on the target lane
- [ ] Window expires with car on correct lane → `golden_lane_passed=True`
- [ ] Window expires with car on wrong lane → `golden_lane_passed=False`

**Sprint 2 — Token Scoring**
- [ ] `get_recent_collections()` returns `['green']` when a green token disappears after being close
- [ ] `shared_data['net_token_score']` increments correctly (verified via debug print)
- [ ] Score correct after 10 green + 3 red collections → net = 7

**Sprint 2 — Tactical Win**
- [ ] `tactical_win_achieved=True` fires when all 5 flags True AND net_score >= 60
- [ ] `tactical_win_achieved` does NOT fire with only 4 flags True
- [ ] `tactical_win_achieved` does NOT fire when net_score < 60 even with all 5 flags

**Integration (Sprint 3)**
- [ ] `python main.py` starts without errors; camera windows appear
- [ ] Full 3-minute run completes without crash or ValueError
- [ ] All 5 events observed and each passage flag set at least once in a run
- [ ] Tactical win print appears when conditions are met
- [ ] Distance score meets or exceeds Phase 2 baseline on a clean run

---

## Scope Decisions

| Decision | Rationale |
|---|---|
| Golden Lane detected via HUD brightness spike + token density (no OCR) | No external dependency; pytesseract adds setup complexity within 55-hour time budget |
| `get_recent_collections()` as a separate function (not a return tuple) | Preserves the existing `detect_tokens()` return type; minimal interface change for `tasks.py` |
| Golden Lane is Priority 3 — above Police | The 5s window is shorter than the 10s police window; missing the lane is harder to recover from |
| `GOLDEN_LANE_NAVIGATE` uses normal tap-steer, not emergency mode | Lane navigation is not time-critical within the 5s window unless a chasing car is simultaneously active |
| Event passage flags set on action (not on simulator confirmation) | Simulator provides no success signal; action execution is the best available proxy |
| Token collection uses disappearance heuristic | No simulator API for collection events; mirrors the police red-collected heuristic that already works |
| No new files added | Preserves Phase 1/2 ownership boundaries; minimises merge conflicts |
| Event rotation timing constants in `config.py` (informational) | Allows Member D to implement proactive positioning without hardcoding values in strategy logic |
