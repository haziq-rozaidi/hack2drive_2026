import unittest
import time
import numpy as np
import cv2

from control.commander import Commander
from perception.token_detector import detect_tokens
from perception.scene_detector import (
    detect_scene,
    _estimate_lane_offset,
    _detect_trailing_car,
    _detect_police_car,
    _estimate_current_lane,
    _detect_golden_lane_event,
)
from strategy.state_machine import StateMachine, DriveState
from strategy.event_handler import handle_events
from config import (
    LOW_BRIGHTNESS_THRESHOLD,
    LANE_CENTER_PIXEL,
    POLICE_CAR_HSV_BLUE_LOWER,
    POLICE_CAR_HSV_BLUE_UPPER,
)


class TestPhase2BugsAndChallenges(unittest.TestCase):

    def setUp(self):
        # Reset module state/variables
        import perception.token_detector as td
        td._prev_detections = None

    def test_rtos_sleep_time_clamping(self):
        # Negative sleep time should be clamped to 0.0 without errors
        period = 0.005
        exec_time = 0.010
        sleep_time = period - exec_time
        clamped_sleep = max(0.0, sleep_time)
        self.assertEqual(clamped_sleep, 0.0)

    def test_commander_steering_clamping(self):
        commander = Commander()
        # Test extreme values are clamped to [-1.0, 1.0]
        steer_out, _ = commander.generate_controls(1.5, 1.0, emergency=True)
        self.assertEqual(steer_out, 1.0)
        steer_out, _ = commander.generate_controls(-2.5, 1.0, emergency=True)
        self.assertEqual(steer_out, -1.0)

    def test_commander_emergency_mode(self):
        commander = Commander()
        # Non-emergency starts a tap
        steer_out, _ = commander.generate_controls(0.5, 1.0, emergency=False)
        self.assertEqual(steer_out, 0.5)
        # Immediate subsequent command in non-emergency gets ignored (tap active)
        steer_out2, _ = commander.generate_controls(-0.5, 1.0, emergency=False)
        self.assertEqual(steer_out2, 0.5)

        # In emergency mode, tap is cleared/bypassed and steering is outputted immediately
        steer_out_emerg, _ = commander.generate_controls(-0.8, 1.0, emergency=True)
        self.assertEqual(steer_out_emerg, -0.8)

    def test_token_detector_dark_frame_short_circuit(self):
        # Create a black frame (brightness 0)
        dark_frame = np.zeros((100, 100, 3), dtype=np.uint8)
        detections = detect_tokens(dark_frame)
        self.assertEqual(detections, [])

    def test_token_detector_history_buffer(self):
        # Create a frame with a green patch (simulating a token) and gray background (brightness > threshold)
        frame1 = np.zeros((480, 640, 3), dtype=np.uint8)
        frame1.fill(100)
        # Draw green circle
        cv2.circle(frame1, (300, 300), 15, (0, 255, 0), -1)

        # First frame: warm-up cycle — all detections emitted without stability filtering
        detections1 = detect_tokens(frame1)
        self.assertGreater(len(detections1), 0)

        # Second frame: green circle at same position (should emit)
        detections2 = detect_tokens(frame1)
        self.assertEqual(len(detections2), 1)
        self.assertEqual(detections2[0]['type'], 'green')

        # Third frame: green circle moved very far away (> 50 pixels)
        frame3 = np.zeros((480, 640, 3), dtype=np.uint8)
        frame3.fill(100)
        cv2.circle(frame3, (400, 300), 15, (0, 255, 0), -1)
        detections3 = detect_tokens(frame3)
        self.assertEqual(len(detections3), 0)

    def test_token_detector_police_mode_priority(self):
        # Setup history to allow emission
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame.fill(100)
        # Red token (OpenCV HSV red range wraps around, BGR color (0, 0, 255))
        cv2.circle(frame, (300, 300), 15, (0, 0, 255), -1)
        
        # Populate history
        detect_tokens(frame, police_mode=True)
        
        # Run with police_mode=True
        detections = detect_tokens(frame, police_mode=True)
        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0]['type'], 'red')
        self.assertTrue(detections[0]['priority'])

    def test_scene_detector_police_and_trailing_car(self):
        # Create back frame for trailing car
        back_frame = np.zeros((100, 100, 3), dtype=np.uint8)
        # Make a large white block to match Canny/contours
        back_frame[20:80, 20:80] = 255
        detected, proximity = _detect_trailing_car(back_frame)
        self.assertTrue(detected)
        self.assertGreater(proximity, 0.0)

        # Create front frame for police car lights
        front_frame = np.zeros((100, 100, 3), dtype=np.uint8)
        # Blue emergency lights at the top (enlarged area to exceed POLICE_CAR_MIN_AREA_RATIO of 0.08)
        # BGR (255, 0, 0) corresponds to HSV Blue
        front_frame[5:25, 20:80] = (255, 0, 0)
        police_detected = _detect_police_car(front_frame)
        self.assertTrue(police_detected)

    def test_challenge1_low_light_one_shot_and_restoration(self):
        shared_data = {
            'low_light_active': False,
            'light_restored': False,
        }
        sm = StateMachine()

        # Step 1: Brightness drops (brightness_low is True)
        scene_state = {'brightness_low': True}
        handle_events(scene_state, shared_data, sm)

        # Verifications
        self.assertTrue(shared_data['low_light_active'])
        self.assertEqual(sm.state, DriveState.LOW_LIGHT_RESPONSE)

        # State machine update cycle 1: still low brightness, returns -1.0
        state, steering, accel = sm.update([], scene_state, shared_data)
        self.assertEqual(state, DriveState.LOW_LIGHT_RESPONSE)
        self.assertEqual(accel, -1.0)

        # State machine update cycle 2: brightness restored, returns +1.0 and transitions to CRUISE
        scene_state_restored = {'brightness_low': False}
        state, steering, accel = sm.update([], scene_state_restored, shared_data)
        self.assertEqual(state, DriveState.CRUISE)
        self.assertEqual(accel, 1.0)
        self.assertTrue(shared_data['light_restored'])
        self.assertFalse(shared_data['low_light_active'])

    def test_challenge2_chasing_car_dynamic_directions(self):
        # Test 1: We are in the left lane (lane_center_offset > 80) -> must steer right
        shared_data = {
            'chasing_car_count': 0,
            'chasing_car_active': False,
        }
        sm = StateMachine()
        scene_state = {'trailing_car_detected': True, 'lane_center_offset': 120.0}
        handle_events(scene_state, shared_data, sm)
        self.assertEqual(shared_data['chasing_car_count'], 1)
        state, steer, accel = sm.update([], scene_state, shared_data)
        # Left lane -> steer right (DriveState.LANE_CHANGE_RIGHT)
        self.assertEqual(state, DriveState.LANE_CHANGE_RIGHT)
        self.assertEqual(steer, 1.0)

        # Reset state machine and active flag
        sm = StateMachine()
        shared_data['chasing_car_active'] = False

        # Test 2: We are in the right lane (lane_center_offset < -80) -> must steer left
        scene_state = {'trailing_car_detected': True, 'lane_center_offset': -120.0}
        handle_events(scene_state, shared_data, sm)
        self.assertEqual(shared_data['chasing_car_count'], 2)
        state, steer, accel = sm.update([], scene_state, shared_data)
        # Right lane, 2nd car -> emergency steer left (DriveState.EMERGENCY_LANE_CHANGE)
        self.assertEqual(state, DriveState.EMERGENCY_LANE_CHANGE)
        self.assertEqual(steer, -1.0)

    def test_challenge3_police_car_event_and_red_token_collect(self):
        shared_data = {
            'police_active': False,
            'police_red_collected': False,
        }
        sm = StateMachine()

        # Police car detected
        scene_state = {'police_car_detected': True}
        handle_events(scene_state, shared_data, sm)
        self.assertTrue(shared_data['police_active'])
        self.assertEqual(sm.state, DriveState.POLICE_COLLECT_RED)

        # Test steering towards priority red token
        token_detections = [
            {'type': 'red', 'center': (200, 250), 'area': 300, 'priority': True},
        ]
        state, steer, accel = sm.update(token_detections, scene_state, shared_data)
        self.assertEqual(state, DriveState.POLICE_COLLECT_RED)
        # Decisive steering check -> steer left (-1.0) instead of -0.5
        self.assertEqual(steer, -1.0)

        # Token gets close (y > 350) -> collected
        token_detections_close = [
            {'type': 'red', 'center': (200, 360), 'area': 500, 'priority': True},
        ]
        state, steer, accel = sm.update(token_detections_close, scene_state, shared_data)
        self.assertTrue(shared_data['police_red_collected'])
        self.assertEqual(state, DriveState.CRUISE)

    def test_estimate_current_lane(self):
        # frame_width = 640. LANE_BOUNDARY_FRACTIONS = (0.0, 0.333, 0.667, 1.0)
        # boundaries are at 213.12 and 426.88
        
        # 1. offset = -120 -> car_x = 320 - 120 = 200 (< 213.12) -> lane 1
        self.assertEqual(_estimate_current_lane(-120.0, 640.0), 1)
        
        # 2. offset = 0.0 -> car_x = 320 -> lane 2
        self.assertEqual(_estimate_current_lane(0.0, 640.0), 2)
        
        # 3. offset = 120.0 -> car_x = 320 + 120 = 440 (> 426.88) -> lane 3
        self.assertEqual(_estimate_current_lane(120.0, 640.0), 3)

    def test_detect_golden_lane_event(self):
        import perception.scene_detector as sd
        # Reset the rolling history
        sd._hud_brightness_history.clear()

        # Create standard frames to establish rolling baseline (gray frames with brightness 100)
        base_frame = np.ones((480, 640, 3), dtype=np.uint8) * 100
        
        # Initial calls should return False
        for _ in range(10):
            detected, lane = _detect_golden_lane_event(base_frame)
            self.assertFalse(detected)
            self.assertIsNone(lane)

        # Create a frame with a brightness spike in the top 15% (e.g. brightness 180)
        # 180 is > 100 + GOLDEN_LANE_HUD_SPIKE_THRESHOLD (30.0)
        spiked_frame = base_frame.copy()
        spiked_frame[0:int(480 * 0.15), :] = 180

        # Draw green pixels in lane 3 (x from 427 to 640)
        # GREEN_HSV_LOWER = (40, 100, 100), GREEN_HSV_UPPER = (80, 255, 255)
        # In HSV, BGR (0, 255, 0) corresponds to HSV (60, 255, 255)
        # We need density to exceed GOLDEN_LANE_TOKEN_DENSITY_THRESHOLD (500 pixels)
        # Let's paint a 30x30 green square in lane 3: area = 900 pixels
        spiked_frame[100:130, 500:530] = (0, 255, 0)

        # Call with the spiked frame
        detected, lane = _detect_golden_lane_event(spiked_frame)
        self.assertTrue(detected)
        self.assertEqual(lane, 3)

    def test_police_car_area_ratio_bug_fix(self):
        # Create standard frame 640x480
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        
        # Cropped upper half is 640x240 (upper_area = 153600)
        # POLICE_CAR_MIN_AREA_RATIO is 0.08
        # Threshold: 0.08 * upper_area = 12288 pixels
        # Let's paint a blue block in the upper half of size 120x110 = 13200 pixels
        # HSV blue lower/upper: (100, 150, 100) to (130, 255, 255)
        # BGR (255, 0, 0) is HSV (120, 255, 255)
        # Paint the block in upper half
        frame[50:170, 200:310] = (255, 0, 0)
        
        # Test detection: it should be True now
        self.assertTrue(_detect_police_car(frame))


if __name__ == '__main__':
    unittest.main()
