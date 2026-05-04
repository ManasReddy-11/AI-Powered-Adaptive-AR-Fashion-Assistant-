"""
gesture_controller.py
=====================
Hand Gesture Recognition for Touchless AR Controls

Uses MediaPipe Hand Landmarker (Tasks API v0.10+) to detect 21 hand keypoints
per hand and interprets spatial relationships between them as high-level gestures.

Recognised Gestures:
  • SWIPE_RIGHT   – move wrist right > threshold  → next outfit
  • SWIPE_LEFT    – move wrist left  > threshold  → previous outfit
  • THUMBS_UP     – thumb raised, all other fingers curled → save snapshot
  • OPEN_PALM     – all 5 fingers extended → pause / resume
  • PEACE         – index + middle extended, rest curled → switch category
  • NONE          – no recognisable gesture

Implementation approach:
  - Each frame, detect hand landmarks (up to 2 hands).
  - Classify static pose (thumbs_up / open_palm / peace / fist).
  - Track wrist x-position over a rolling window to detect swipes.


"""

import os
import urllib.request
from collections import deque

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

# ──────────────────────────────────────────────────────────────────────────────
# Hand landmark indices (MediaPipe 21-point hand model)
# ──────────────────────────────────────────────────────────────────────────────
WRIST        = 0
THUMB_CMC    = 1;  THUMB_MCP  = 2;  THUMB_IP   = 3;  THUMB_TIP  = 4
INDEX_MCP    = 5;  INDEX_PIP  = 6;  INDEX_DIP  = 7;  INDEX_TIP  = 8
MIDDLE_MCP   = 9;  MIDDLE_PIP = 10; MIDDLE_DIP = 11; MIDDLE_TIP = 12
RING_MCP     = 13; RING_PIP   = 14; RING_DIP   = 15; RING_TIP   = 16
PINKY_MCP    = 17; PINKY_PIP  = 18; PINKY_DIP  = 19; PINKY_TIP  = 20

HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)

# Swipe detection parameters
SWIPE_WINDOW   = 12       # number of frames tracked
SWIPE_THRESHOLD = 0.10    # normalised x-distance to trigger a swipe (10% of frame)
GESTURE_COOLDOWN = 15     # frames to wait before re-triggering the same gesture


class GestureController:
    """
    Detects hand gestures from a live BGR frame.

    Usage:
        gc = GestureController(model_dir="models/")
        gesture = gc.detect(bgr_frame)   # returns gesture string or 'NONE'
    """

    def __init__(self, model_dir: str):
        model_path = os.path.join(model_dir, "hand_landmarker.task")
        self._download_if_needed(model_path)

        options = mp_vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            running_mode=mp_vision.RunningMode.IMAGE,
            num_hands=1,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._landmarker  = mp_vision.HandLandmarker.create_from_options(options)
        self._wrist_hist  = deque(maxlen=SWIPE_WINDOW)   # rolling wrist x history
        self._cooldown    = 0                             # gesture cooldown counter
        print("[GestureController] Initialised ✓")

    # ── Private helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _download_if_needed(path: str):
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            print(f"[GestureController] Downloading model → {path} …")
            urllib.request.urlretrieve(HAND_MODEL_URL, path)
            print("[GestureController] Download complete.")

    @staticmethod
    def _is_finger_up(lm, tip_idx: int, pip_idx: int) -> bool:
        """Return True if the finger tip is above (smaller y) the PIP joint."""
        return lm[tip_idx].y < lm[pip_idx].y

    def _classify_static(self, lm, handedness: str) -> str:
        """
        Classify the static hand pose from landmark geometry.
        Returns one of: THUMBS_UP, OPEN_PALM, PEACE, FIST, or NONE.
        """
        # Finger extension flags
        index_up  = self._is_finger_up(lm, INDEX_TIP,  INDEX_PIP)
        middle_up = self._is_finger_up(lm, MIDDLE_TIP, MIDDLE_PIP)
        ring_up   = self._is_finger_up(lm, RING_TIP,   RING_PIP)
        pinky_up  = self._is_finger_up(lm, PINKY_TIP,  PINKY_PIP)

        # Thumb: check horizontal spread relative to index MCP
        if handedness == "Right":
            thumb_up = lm[THUMB_TIP].x < lm[INDEX_MCP].x
        else:
            thumb_up = lm[THUMB_TIP].x > lm[INDEX_MCP].x

        # Thumb UP: thumb raised, all fingers curled
        if thumb_up and not index_up and not middle_up and not ring_up and not pinky_up:
            return "THUMBS_UP"

        # Open palm: all 5 fingers extended
        if index_up and middle_up and ring_up and pinky_up:
            return "OPEN_PALM"

        # Peace sign: index + middle up, rest curled
        if index_up and middle_up and not ring_up and not pinky_up:
            return "PEACE"

        # Fist: all fingers curled
        if not index_up and not middle_up and not ring_up and not pinky_up:
            return "FIST"

        return "NONE"

    def _detect_swipe(self, wrist_x: float) -> str:
        """
        Push the current wrist x (normalised) into the rolling history and
        check for significant horizontal movement (swipe).
        """
        self._wrist_hist.append(wrist_x)
        if len(self._wrist_hist) < SWIPE_WINDOW:
            return "NONE"

        delta = self._wrist_hist[-1] - self._wrist_hist[0]
        if delta > SWIPE_THRESHOLD:
            self._wrist_hist.clear()
            return "SWIPE_RIGHT"
        if delta < -SWIPE_THRESHOLD:
            self._wrist_hist.clear()
            return "SWIPE_LEFT"
        return "NONE"

    # ── Public API ─────────────────────────────────────────────────────────────

    def detect(self, bgr_frame: np.ndarray) -> str:
        """
        Detect a gesture in the given BGR frame.

        Priority order:
          1. Static poses (THUMBS_UP, OPEN_PALM, PEACE)
          2. Dynamic swipes (SWIPE_LEFT, SWIPE_RIGHT)
          3. NONE

        A cooldown counter prevents repeated firing of the same gesture.

        Returns:
            Gesture name string: 'THUMBS_UP' | 'OPEN_PALM' | 'PEACE' |
                                 'SWIPE_LEFT' | 'SWIPE_RIGHT' | 'NONE'
        """
        rgb    = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect(mp_img)

        if not result.hand_landmarks:
            self._wrist_hist.clear()
            if self._cooldown > 0:
                self._cooldown -= 1
            return "NONE"

        lm         = result.hand_landmarks[0]
        handedness = (result.handedness[0][0].display_name
                      if result.handedness else "Right")

        # Always update wrist history (even during cooldown) so swipe tracking
        # accumulates continuously without gaps.
        swipe = self._detect_swipe(lm[WRIST].x)

        # Decrement cooldown; skip firing a new gesture until it expires.
        if self._cooldown > 0:
            self._cooldown -= 1
            return "NONE"

        # Static gesture classification
        static = self._classify_static(lm, handedness)

        # Priority: THUMBS_UP > SWIPE > OPEN_PALM / PEACE
        # OPEN_PALM must NOT block swipes (users naturally swipe with open hand)
        gesture = "NONE"
        if static == "THUMBS_UP":
            gesture = "THUMBS_UP"
        elif swipe != "NONE":
            gesture = swipe
        elif static in ("OPEN_PALM", "PEACE"):
            gesture = static

        if gesture != "NONE":
            self._cooldown = GESTURE_COOLDOWN

        return gesture
