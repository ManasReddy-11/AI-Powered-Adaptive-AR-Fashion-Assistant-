"""
pose_analyzer.py
================
Real-time Human Body Pose Estimation and Measurement Analysis

Uses MediaPipe Pose Landmarker (Tasks API v0.10+) to detect 33 body keypoints
and derives clothing-relevant body measurements from them.

Key Capabilities:
  • Detects shoulder, hip, knee, and ankle landmarks in real time
  • Computes shoulder width, hip width, torso height in pixel space
  • Estimates clothing size (S / M / L) using proportional heuristics
  • Analyses skin tone from the facial region for colour recommendations


"""

import os
import urllib.request

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

# ──────────────────────────────────────────────────────────────────────────────
# MediaPipe landmark indices  (COCO-33 convention)
# ──────────────────────────────────────────────────────────────────────────────
NOSE           = 0
LEFT_SHOULDER  = 11
RIGHT_SHOULDER = 12
LEFT_HIP       = 23
RIGHT_HIP      = 24
LEFT_KNEE      = 25
RIGHT_KNEE     = 26
LEFT_ANKLE     = 27
RIGHT_ANKLE    = 28

# Lightweight pose model (~4 MB)
POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)

# Size thresholds: relative shoulder width (shoulder_px / frame_width)
# Empirically calibrated for webcam distances of 0.5–1.5 m
SIZE_THRESHOLDS = {"S": 0.22, "M": 0.32}

# Colour palette recommendations per skin tone
SKIN_TONE_COLORS = {
    "Light":  ["Navy Blue", "Burgundy", "Forest Green", "Charcoal Grey"],
    "Medium": ["White", "Coral", "Sky Blue", "Golden Yellow"],
    "Olive":  ["Earthy Brown", "Teal", "Deep Purple", "Rust Orange"],
    "Dark":   ["Bright White", "Neon Yellow", "Pastel Pink", "Cobalt Blue"],
}


class PoseAnalyzer:
    """
    Wraps MediaPipe Pose Landmarker for body keypoint detection and
    measurement extraction.

    Usage:
        analyzer = PoseAnalyzer(model_dir="models/")
        landmarks = analyzer.detect(bgr_frame)
        if landmarks:
            m    = analyzer.get_measurements(landmarks, h, w)
            size = analyzer.recommend_size(m)
            tone = analyzer.get_skin_tone(bgr_frame, landmarks, h, w)
    """

    def __init__(self, model_dir: str):
        model_path = os.path.join(model_dir, "pose_landmarker_lite.task")
        self._download_if_needed(model_path)

        options = mp_vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            running_mode=mp_vision.RunningMode.IMAGE,
            num_poses=1,
            min_pose_detection_confidence=0.55,
            min_pose_presence_confidence=0.55,
            min_tracking_confidence=0.55,
        )
        self._landmarker = mp_vision.PoseLandmarker.create_from_options(options)
        print("[PoseAnalyzer] Initialised ✓")

    # ── Private helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _download_if_needed(path: str):
        """Download the pose landmarker model if it is not already cached."""
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            print(f"[PoseAnalyzer] Downloading model → {path} …")
            urllib.request.urlretrieve(POSE_MODEL_URL, path)
            print("[PoseAnalyzer] Download complete.")

    # ── Public API ─────────────────────────────────────────────────────────────

    def detect(self, bgr_frame: np.ndarray):
        """
        Run pose inference on a single BGR frame.

        Args:
            bgr_frame: OpenCV BGR image (H×W×3 numpy array).

        Returns:
            List of 33 NormalizedLandmark objects, or None if no person found.
        """
        rgb    = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect(mp_img)
        return result.pose_landmarks[0] if result.pose_landmarks else None

    def get_measurements(self, landmarks, frame_h: int, frame_w: int) -> dict:
        """
        Convert normalised landmarks to pixel-space body measurements.

        Args:
            landmarks : list of 33 NormalizedLandmark (x,y in 0..1 range)
            frame_h   : frame height in pixels
            frame_w   : frame width in pixels

        Returns:
            dict containing –
              shoulder_w_px   : shoulder width in pixels
              hip_w_px        : hip width in pixels
              torso_h_px      : torso height (shoulder-mid to hip-mid) in px
              rel_shoulder    : shoulder_w / frame_w  (0..1 fraction)
              ls_px, rs_px    : left/right shoulder pixel coordinates
              lh_px, rh_px    : left/right hip pixel coordinates
        """
        def to_px(lm):
            return int(lm.x * frame_w), int(lm.y * frame_h)

        ls = to_px(landmarks[LEFT_SHOULDER])
        rs = to_px(landmarks[RIGHT_SHOULDER])
        lh = to_px(landmarks[LEFT_HIP])
        rh = to_px(landmarks[RIGHT_HIP])

        shoulder_w     = abs(ls[0] - rs[0])
        hip_w          = abs(lh[0] - rh[0])
        mid_shoulder_y = (ls[1] + rs[1]) // 2
        mid_hip_y      = (lh[1] + rh[1]) // 2
        torso_h        = abs(mid_shoulder_y - mid_hip_y)
        rel_shoulder   = shoulder_w / max(frame_w, 1)

        return {
            "shoulder_w_px": shoulder_w,
            "hip_w_px"     : hip_w,
            "torso_h_px"   : torso_h,
            "rel_shoulder" : round(rel_shoulder, 4),
            "ls_px"        : ls,
            "rs_px"        : rs,
            "lh_px"        : lh,
            "rh_px"        : rh,
        }

    @staticmethod
    def recommend_size(measurements: dict) -> str:
        """
        Infer clothing size from relative shoulder width.

        Relative shoulder width = shoulder_px / frame_width.
        Thresholds calibrated for typical webcam distances (50–150 cm).
        """
        rel = measurements.get("rel_shoulder", 0)
        if rel < SIZE_THRESHOLDS["S"]:
            return "S"
        elif rel < SIZE_THRESHOLDS["M"]:
            return "M"
        return "L"

    @staticmethod
    def get_skin_tone(bgr_frame: np.ndarray, landmarks,
                      frame_h: int, frame_w: int) -> str:
        """
        Estimate skin tone by sampling a small patch near the nose/chin.

        The brightness of the sampled patch is compared against empirically
        determined thresholds to return one of:
            'Light', 'Medium', 'Olive', 'Dark'
        """
        nx = int(landmarks[NOSE].x * frame_w)
        ny = int(landmarks[NOSE].y * frame_h)

        # 24×24 patch slightly below the nose (cheek/chin region)
        y1 = max(0, ny + 8);  y2 = min(frame_h, ny + 32)
        x1 = max(0, nx - 12); x2 = min(frame_w, nx + 12)
        patch = bgr_frame[y1:y2, x1:x2]

        if patch.size == 0:
            return "Medium"

        brightness = float(patch.mean())
        if brightness > 190:
            return "Light"
        elif brightness > 150:
            return "Medium"
        elif brightness > 105:
            return "Olive"
        return "Dark"

    @staticmethod
    def get_color_recommendations(skin_tone: str) -> list:
        """Return a list of recommended clothing colours for the given skin tone."""
        return SKIN_TONE_COLORS.get(skin_tone, SKIN_TONE_COLORS["Medium"])
