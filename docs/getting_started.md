# Speed Trials 2D — Getting Started

*Real-Time and Concurrent Software Development — Faculty of Computing, UTM, Skudai*

---

## Join the Discord

Make sure to rename your Discord to: **TeamName_Section_FullName**

After you rename, an admin will assign a role and a team channel. Teams must display at least once a week collaboration on the RTSE Lab.

---

## Setup

### 1. Download GitHub Release

1. Go to `https://github.com/MokhtarOuardi/Hack2Drive_2026/releases` and download the latest **Phase 1** release.
2. Download the latest release archive (`.zip` or `.tar.gz`).
3. Extract the contents to your working directory.

You should see a structure similar to:

```txt
RTSE_Phase 1_VN.N/
├── SpeedTrials2D/
├── test_communication.py
├── sample_drive.py
└── requirements.txt
```

### 2. Install Python Requirements

Ensure you have Python 3.8+ installed.

Open a terminal inside the project folder and run:

```bash
pip install -r requirements.txt
```

### 3. Run the Simulator

Launch the environment:

```bash
./SpeedTrials2D/SpeedTrials2D.exe
```

On Windows, you can also double-click the executable.

Make sure the simulation window opens correctly before proceeding.

### 4. Understand Example Scripts

Before coding your own solution, review the provided scripts:

#### `test_communication.py`

- Demonstrates how to send and receive data from the simulator.
- Use it to test if you can receive the camera feed from the simulation.
- Your code shouldn't follow this code format.

#### `sample_drive.py`

- Basic example of controlling the car.
- This is the code format you must use for RTOS compliance.
- Shows how to read, process, and control.

Take time to understand how input is mapped to vehicle movement.

### 5. Detect Token Using OpenCV

These are examples. You are allowed and encouraged to use any libraries that suit you. You may train a YOLO model, for example.

Example approach:

```python
import cv2
import numpy as np

frame = cv2.imread("frame.png")  # In your code, you must replace this with the
# frame coming from SpeedTrials2D.exe

hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

# Example: detect a red token
lower_red = np.array([0, 120, 70])
upper_red = np.array([10, 255, 255])

mask = cv2.inRange(hsv, lower_red, upper_red)

contours, _ = cv2.findContours(
    mask,
    cv2.RETR_TREE,
    cv2.CHAIN_APPROX_SIMPLE
)

if contours:
    largest = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(largest)
    token_center = (x + w // 2, y + h // 2)

    cv2.circle(frame, token_center, 5, (0, 255, 0), -1)
```

### 6. Send Control Commands

You send continuous control signals to the simulator using a socket connection.

You will control the car using two floating-point values:

- `steering_input`: `-1.0` (left) to `1.0` (right)
- `acceleration_input`: `-1.0` (reverse) to `1.0` (forward)

---

## Verification

After completing the previous setup steps, the simulator window should appear as shown.

> *[Image omitted]*

**Simulator Ready** — Pressing `R` resets the simulation.

---

## Attention!

**Read the comments** in `sample_drive.py`. It is important to follow the RTOS format in order for your code to be eligible. You must follow scheduling instructions.

---

## Running the Scripts

Running either Python script along with the simulation should display the following windows.

> *[Image omitted]*

**Script Ready** — As long as you follow the RTOS code structure and comply to the perceive, compute and actuate pipeline, there are no limits to the algorithm you implement. Game abuses or cheats are not allowed; your code will be reviewed.

---

## Getting Started with Computer Vision

Link: <https://learnopencv.com/getting-started-with-opencv/>

---

## Attention! — Steering Input

When sending a steering action to the control port you need to **tap** the steering input.

**Example — Moving 1 lane to the right:**

```python
Steering_input = 0.0
wait()
Steering_input = 1.0
wait()
Steering_input = 0.0
```

---

This is a simple demo with detect green token logic. Your turn to code the perfect logic that goes the furthest in 60 sec.

**Good Luck & Have Fun =)**

---

## Phase 1 — Game Rules

### Objective

- Maximize distance travelled in 60 sec.
- Collect the least amount of red and yellow tokens.
- Survive RTSE challenges & random events.

### Core Gameplay

Python controls a Unity simulation using real-time camera input. Performance is tied to efficiency, reaction, and stability under corruption.

### Scoring Factors

- Distance covered
- Consistency over 10 runs
- Event success rate
- Penalty minimization

### Dynamic Events & Tokens

- **Green:** +10% speed
- **Red:** -20% speed
- **Yellow:** Randomized —
  - 20% → Next token type hidden
  - 20% → Tokens invisible for 5s
  - 20% → Camera input delay (5s)
  - 20% → Action output delay (5s)
  - 20% → Corrupted camera input (5s)

### Events

- **Trailing Car:** Must switch lanes before collision or -50% speed.
- **Police:** Catch next Red Token or -50% speed.
- **Low Brightness:** Turn the light ON or all tokens become Yellow.

> **WIN CONDITION: HIGHEST DISTANCE SCORE AFTER 60s**

---

## Weekly Progress

Submit a link for a short demo every Tuesday to show your progress. A link and QR will be shared on Discord. Your leaderboard rank will be used for seeding during the final competition.

> *[Leaderboard image omitted]*

---

## Github

Every team must have a GitHub repo with their algo. Each member must commit at least once per week. The commit must include a valuable contribution. You may keep your GitHub private until the assessment phase.

---

## Assessment: Individual Contribution Video

> *[Image omitted]*

**Showcase Your Individual Impact:**
- Demonstrate your specific technical work.
- Explain your contribution and its value.
- Illustrate your understanding of the code.

---

## Tournament Style

- Challenge your classmates and demonstrate your algo and strategy performance.

---

## New Challenges

- 48 hours before the final race, new tokens & events will be added to challenge your adaptability.
- New Challenges / New Tokens
- 48 hours to tune your algo & strategy
- Live race against other teams

---

## Weekly Leaderboard Rank Advantage

- The highest ranked teams in the leaderboard get to select their opponent for round 1 of the competition.