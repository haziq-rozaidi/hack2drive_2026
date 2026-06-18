# =============================================================
# Speed Trials 2D — Central Configuration
# All tunables live here. Do not hard-code values elsewhere.
# Tune this file against live simulator footage.
# =============================================================

# ---- Network ----
CAMERA_HOST: str = '127.0.0.1'
FRONT_CAMERA_PORT: int = 8080
BACK_CAMERA_PORT: int = 8082
CONTROL_HOST: str = '127.0.0.1'
CONTROL_PORT: int = 8081

# ---- Task Scheduling (seconds) ----
CAMERA_TASK_PERIOD: float = 0.005
PROCESSING_TASK_PERIOD: float = 0.005
CONTROL_TASK_PERIOD: float = 0.005

# ---- Token Detection (HSV bounds) ----
MIN_TOKEN_AREA: int = 200            # minimum contour area in pixels²

# Green token (+10% speed — collect these)
GREEN_HSV_LOWER = (40, 100, 100)
GREEN_HSV_UPPER = (80, 255, 255)

# Red token (-20% speed — avoid these)
# Two ranges because hue wraps around 0/180 in OpenCV HSV
RED_HSV_LOWER1 = (0, 120, 70)
RED_HSV_UPPER1 = (10, 255, 255)
RED_HSV_LOWER2 = (170, 120, 70)
RED_HSV_UPPER2 = (180, 255, 255)

# Yellow token (randomised effects — handle carefully)
YELLOW_HSV_LOWER = (20, 100, 100)
YELLOW_HSV_UPPER = (35, 255, 255)

# ---- Scene Detection ----
LOW_BRIGHTNESS_THRESHOLD: int = 50          # mean pixel value below this = low brightness event
LANE_CENTER_PIXEL: int = 320                # expected horizontal centre of 640 px frame
TRAILING_CAR_MIN_AREA_RATIO: float = 0.05  # trailing car must occupy at least this fraction of frame
TRAILING_CAR_WIDTH_RATIO: float = 0.6      # trailing car contour must span this fraction of frame width

# ---- Control ----
STEERING_TAP_DURATION: float = 0.05   # seconds to hold steering input before returning to 0
DEFAULT_ACCELERATION: float = 1.0     # constant forward acceleration value
LANE_CHANGE_STEER: float = 1.0        # absolute steering value for a lane change tap
LANE_CHANGE_HOLD_TIME: float = 0.3    # how long the state machine stays in a lane-change state (s)

# ---- Token Proximity Thresholds ----
TOKEN_NEAR_Y: int = 200              # y-pixel below which a token is considered "near" (0 = top)
TOKEN_CENTER_DEADBAND: int = 40      # pixel deadband for green token centering (avoids oscillation)

# =============================================================
# Phase 2 — New constants for Challenge 1, 2, 3 and frame health
# =============================================================

# ---- Challenge 1 — Low Light ----
LOW_LIGHT_RESTORE_ACCEL: float = -1.0      # acceleration value sent once to restore the light

# ---- Challenge 2 — Chasing Car ----
CHASING_CAR_DEADLINE_1: float = 10.0               # seconds to avoid on first appearance
CHASING_CAR_DEADLINE_2: float = 3.0                # seconds to avoid on second appearance
LANE_CHANGE_HOLD_TIME_EMERGENCY: float = 0.15      # tighter hold duration for urgent lane change

# ---- Challenge 3 — Police Car ----
POLICE_EVENT_DURATION: float = 10.0                # seconds the police event window stays open
POLICE_CAR_MIN_AREA_RATIO: float = 0.08            # min contour area fraction to confirm police car
POLICE_CAR_HSV_BLUE_LOWER = (100, 150, 100)        # HSV lower bound for police emergency lights
POLICE_CAR_HSV_BLUE_UPPER = (130, 255, 255)        # HSV upper bound for police emergency lights

# ---- Frame Health ----
FRAME_STALENESS_THRESHOLD: float = 1.0     # seconds before a frame is considered stale

# =============================================================
# Phase 3 — New constants for Golden Lane, Tactical Win, and
#            token collection detection.
#            Circulate this file to all members at Sprint 0 merge.
# =============================================================

# ---- Game Duration ----
GAME_DURATION: float = 180.0               # seconds (Phase 3: 3-minute race)

# ---- Golden Lane Event ----
GOLDEN_LANE_DURATION: float = 5.0          # seconds the golden lane window is open
NUM_LANES: int = 3                         # number of lanes in the track
# Fractions of frame width defining left-edge of each lane [lane1_left, lane2_left, lane3_left, right-edge]
LANE_BOUNDARY_FRACTIONS: tuple = (0.0, 0.333, 0.667, 1.0)

# Golden lane HUD / token-density detection tuning (Member C tunes against live footage)
GOLDEN_LANE_HUD_SPIKE_THRESHOLD: float = 30.0    # brightness delta above rolling baseline to flag a HUD flash
GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD: int = 500   # min green pixels in a lane segment to confirm lane number

# ---- Tactical Win Condition ----
TACTICAL_WIN_NET_SCORE: int = 60           # green_collected − red_collected must reach this value

# ---- Token Collection Detection ----
# A token that was visible in the previous frame with center_y > COLLECTION_NEAR_Y
# and area > COLLECTION_PROXIMITY_AREA and is now absent is assumed collected.
COLLECTION_NEAR_Y: int = 300              # y-pixel threshold — tune against live footage
COLLECTION_PROXIMITY_AREA: int = 800     # minimum contour area to count as "close enough to collect"

# ---- Event Rotation Timing (seconds within each 60 s cycle — informational) ----
# Member D can use these to implement proactive positioning without hardcoding values.
DARKNESS_WINDOW_END: float = 30.0          # darkness event clears by this second in each cycle
POLICE_WINDOW_START: float = 30.0          # police car appears no earlier than this second
POLICE_WINDOW_END: float = 50.0            # police car event clears by this second
CHASING_CAR_A_WINDOW_END: float = 30.0    # first chasing car appears in 0–30 s window
CHASING_CAR_B_FIXED_TIME: float = 50.0    # second chasing car always appears at ~50 s
GOLDEN_LANE_WINDOW_END: float = 55.0       # golden lane event clears by this second
