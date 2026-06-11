# RTSE Phase 1 — Speed Trials 2D Autonomous Driver

A real-time autonomous driving agent for the Speed Trials 2D simulator, built on a Windows-native RTOS scheduling framework with periodic tasks, priority-based preemption, and modular perception/strategy/control pipelines.

## Project Structure

```
RTSE_Phase_1_V1.0/
├── main.py                    # Entry point — initialises network and launches RT tasks
├── config.py                  # Centralised tunables (network, timing, HSV bounds, thresholds)
├── requirements.txt
├── core/                      # Scheduling infrastructure
│   ├── rtos.py                # RTTask + TaskPriority (Win32 thread priority)
│   ├── shared_state.py        # Shared data dictionary + Lock/Event
│   └── tasks.py               # RT task wrappers (glue layer)
├── networking/
│   ├── camera_client.py       # TCP camera stream receivers
│   └── control_server.py      # TCP control command server
├── perception/
│   ├── token_detector.py      # HSV colour-based token detection
│   └── scene_detector.py      # Lane offset, trailing car, brightness events
├── strategy/
│   ├── state_machine.py       # Priority FSM (CRUISE / COLLECT / AVOID / LANE_CHANGE)
│   └── event_handler.py       # Scene-event dispatcher
├── control/
│   └── commander.py           # Tap-steering pulse logic
├── tests/
│   └── test_token_detector.py # Offline token detection validator
├── legacy/                    # Superseded reference scripts (not part of main pipeline)
│   ├── sample_drive.py
│   └── test_communication.py
├── docs/
│   ├── plan.md
│   └── getting_started.md
└── SpeedTrials2D/             # Simulator binary
```

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

Press `Ctrl+C` to terminate cleanly.

## Running the Token Detector Test

```bash
# Place a front_test.png in the project root, then:
python tests/test_token_detector.py
# Output saved as token_debug_output.png
```
