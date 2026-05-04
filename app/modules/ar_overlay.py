"""
ar_overlay.py
=============
Augmented Reality Clothing Overlay and HUD Renderer

Handles all frame-level rendering operations:
  • Alpha-blended overlay of transparent PNG shirt/pants images onto the
    live camera feed, anchored to MediaPipe body landmarks.
  • On-screen HUD displaying body measurements, size recommendation,
    skin tone, and active gesture.
  • Snapshot saving to the static/snapshots/ directory.

Overlay Placement Algorithm:
  1. Compute shoulder width in pixels from MediaPipe landmarks.
  2. Scale the shirt image proportionally (fixedRatio × shirt_scale).
  3. Anchor the top-left corner relative to the shoulder midpoint.
  4. Repeat for pants anchored at the hip landmarks.
  5. Alpha-blend each clothing image into the frame using the PNG alpha
     channel as a per-pixel mask.


"""

import os
import time
from datetime import datetime

import cv2
import numpy as np

# ──────────────────────────────────────────────────────────────────────────────
# Fixed aspect-ratio constants  (pixels derived from garment design specs)
# ──────────────────────────────────────────────────────────────────────────────
SHIRT_ASPECT       = 650 / 510       # shirt height / width ratio
PANTS_ASPECT       = 1000 / 510      # pants height / width ratio
FIXED_RATIO        = 320 / 200       # shoulder-to-shirt-width expansion factor

# HUD appearance
HUD_FONT       = cv2.FONT_HERSHEY_SIMPLEX
HUD_SCALE      = 0.55
HUD_THICKNESS  = 1
HUD_COLOR      = (255, 255, 255)     # white text
HUD_BG_COLOR   = (30, 30, 30)        # dark background bar
HUD_ACCENT     = (0, 255, 180)       # cyan-green accent for size badge

# Gesture icon colours
GESTURE_COLORS = {
    "SWIPE_RIGHT" : (0, 200, 255),
    "SWIPE_LEFT"  : (0, 200, 255),
    "THUMBS_UP"   : (0, 255, 100),
    "OPEN_PALM"   : (255, 200, 0),
    "PEACE"       : (200, 100, 255),
}


class AROverlay:
    """
    Performs AR overlay and HUD rendering on live video frames.

    Usage:
        overlay = AROverlay(snapshot_dir="static/snapshots/")
        frame   = overlay.render(
            frame, landmarks, shirt_img, pants_img,
            shirt_offset=(0,0), pants_offset=(0,0),
            shirt_scale=1.0, pants_scale=1.0,
            measurements=m, size="M", skin_tone="Medium",
            gesture="NONE"
        )
    """

    def __init__(self, snapshot_dir: str):
        os.makedirs(snapshot_dir, exist_ok=True)
        self._snapshot_dir = snapshot_dir

    # ── Alpha blending core ────────────────────────────────────────────────────

    @staticmethod
    def _blend(background: np.ndarray, overlay: np.ndarray,
               x: int, y: int) -> np.ndarray:
        """
        Composite an RGBA overlay image onto the BGR background at (x, y).

        Uses the overlay's alpha channel as a per-pixel opacity mask:
            result = (1 - alpha) * background + alpha * overlay_rgb

        Args:
            background : BGR frame (H×W×3)
            overlay    : BGRA image (h×w×4) – must have 4 channels
            x, y       : top-left corner for placement

        Returns:
            Modified BGR frame.
        """
        bh, bw = background.shape[:2]
        oh, ow = overlay.shape[:2]

        # Clip to frame boundaries
        x  = max(0, x);  y = max(0, y)
        x2 = min(bw, x + ow)
        y2 = min(bh, y + oh)
        ow = x2 - x;     oh = y2 - y

        if ow <= 0 or oh <= 0:
            return background

        roi     = background[y:y2, x:x2]
        ovl_rgb = overlay[:oh, :ow, :3].astype(np.float32)
        alpha   = overlay[:oh, :ow, 3:4].astype(np.float32) / 255.0

        blended = (1.0 - alpha) * roi.astype(np.float32) + alpha * ovl_rgb
        background[y:y2, x:x2] = blended.clip(0, 255).astype(np.uint8)
        return background

    # ── Garment overlay helpers ────────────────────────────────────────────────

    @staticmethod
    def _load_garment(path: str) -> np.ndarray | None:
        """Load a garment PNG (with alpha). Returns None on failure."""
        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            return None
        # Ensure 4 channels (BGRA)
        if img.shape[2] == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
        return img

    def _overlay_shirt(self, frame: np.ndarray, landmarks,
                       shirt_path: str,
                       offset_x: int, offset_y: int,
                       scale: float) -> np.ndarray:
        """
        Place the shirt image anchored to the shoulder landmarks.

        The shirt width = shoulder_pixel_distance × FIXED_RATIO × scale.
        The top-left is offset left by 15% of shirt width to centre it.
        The top is offset upward by 18% of shirt height to cover the neck.
        """
        if not shirt_path or not os.path.exists(shirt_path):
            return frame

        ih, iw = frame.shape[:2]
        ls = (int(landmarks[11].x * iw), int(landmarks[11].y * ih))
        rs = (int(landmarks[12].x * iw), int(landmarks[12].y * ih))

        shirt_w = int(abs(ls[0] - rs[0]) * FIXED_RATIO * scale)
        shirt_h = int(shirt_w * SHIRT_ASPECT)
        if shirt_w <= 0 or shirt_h <= 0:
            return frame

        img = self._load_garment(shirt_path)
        if img is None:
            return frame
        img = cv2.resize(img, (shirt_w, shirt_h))

        # Anchor position
        top_x = (min(ls[0], rs[0]) - int(shirt_w * 0.15)) + offset_x
        top_y = (min(ls[1], rs[1]) - int(shirt_h * 0.18)) + offset_y
        top_x = max(0, min(iw - shirt_w, top_x))
        top_y = max(0, min(ih - shirt_h, top_y))

        return self._blend(frame, img, top_x, top_y)

    def _overlay_pants(self, frame: np.ndarray, landmarks,
                       pants_path: str,
                       offset_x: int, offset_y: int,
                       scale: float) -> np.ndarray:
        """
        Place the pants image anchored to the hip landmarks.
        """
        if not pants_path or not os.path.exists(pants_path):
            return frame

        ih, iw = frame.shape[:2]
        lh = (int(landmarks[23].x * iw), int(landmarks[23].y * ih))
        rh = (int(landmarks[24].x * iw), int(landmarks[24].y * ih))

        pants_w = int(abs(lh[0] - rh[0]) * FIXED_RATIO * scale)
        pants_h = int(pants_w * PANTS_ASPECT)
        if pants_w <= 0 or pants_h <= 0:
            return frame

        img = self._load_garment(pants_path)
        if img is None:
            return frame
        img = cv2.resize(img, (pants_w, pants_h))

        top_x = (min(lh[0], rh[0]) - int(pants_w * 0.15)) + offset_x
        top_y = min(lh[1], rh[1]) + offset_y
        top_x = max(0, min(iw - pants_w, top_x))
        top_y = max(0, min(ih - pants_h, top_y))

        return self._blend(frame, img, top_x, top_y)

    # ── HUD rendering ──────────────────────────────────────────────────────────

    @staticmethod
    def _draw_hud(frame: np.ndarray, measurements: dict,
                  size: str, skin_tone: str,
                  gesture: str, colors: list) -> np.ndarray:
        """
        Draw a semi-transparent information overlay (HUD) at the bottom of frame.

        Displays: body measurements · size badge · skin tone · gesture · colour tips.
        """
        h, w = frame.shape[:2]
        bar_h = 90

        # Dark semi-transparent bar at the bottom
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, h - bar_h), (w, h), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)

        # ── Row 1: measurements ───────────────────────────────────────────────
        sw = measurements.get("shoulder_w_px", 0)
        hip = measurements.get("hip_w_px", 0)
        line1 = f"Shoulder: {sw}px  |  Hip: {hip}px  |  Tone: {skin_tone}"
        cv2.putText(frame, line1, (10, h - bar_h + 22),
                    HUD_FONT, HUD_SCALE, HUD_COLOR, HUD_THICKNESS, cv2.LINE_AA)

        # ── Size badge (right side) ────────────────────────────────────────────
        badge_text = f" SIZE: {size} "
        (bw, bh), _ = cv2.getTextSize(badge_text, HUD_FONT, 0.75, 2)
        bx = w - bw - 15
        by = h - bar_h + 5
        cv2.rectangle(frame, (bx - 5, by), (bx + bw + 5, by + bh + 8),
                      HUD_ACCENT, -1)
        cv2.putText(frame, badge_text, (bx, by + bh + 2),
                    HUD_FONT, 0.75, (20, 20, 20), 2, cv2.LINE_AA)

        # ── Row 2: colour tips ─────────────────────────────────────────────────
        color_str = "Colours: " + " · ".join(colors[:3])
        cv2.putText(frame, color_str, (10, h - bar_h + 48),
                    HUD_FONT, HUD_SCALE, (180, 230, 255), HUD_THICKNESS, cv2.LINE_AA)

        # ── Row 3: active gesture ──────────────────────────────────────────────
        if gesture and gesture != "NONE":
            g_color = GESTURE_COLORS.get(gesture, HUD_COLOR)
            cv2.putText(frame, f"Gesture: {gesture}", (10, h - bar_h + 74),
                        HUD_FONT, HUD_SCALE, g_color, HUD_THICKNESS, cv2.LINE_AA)

        # ── Project watermark ─────────────────────────────────────────────────
        watermark = "AR Fashion Assistant"
        cv2.putText(frame, watermark, (10, 25),
                    HUD_FONT, 0.45, (200, 200, 200), 1, cv2.LINE_AA)

        return frame

    # ── Snapshot ───────────────────────────────────────────────────────────────

    def save_snapshot(self, frame: np.ndarray) -> str:
        """
        Save the current frame as a timestamped JPEG in the snapshot directory.

        Returns the filename (not the full path).
        """
        ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"outfit_{ts}.jpg"
        full_path = os.path.join(self._snapshot_dir, filename)
        cv2.imwrite(full_path, frame)
        print(f"[AROverlay] Snapshot saved → {full_path}")
        return filename

    # ── Master render call ────────────────────────────────────────────────────

    def render(self, frame: np.ndarray, landmarks,
               shirt_path: str, pants_path: str,
               shirt_offset: tuple = (0, 0),
               pants_offset: tuple = (0, 0),
               shirt_scale: float = 1.0,
               pants_scale: float = 1.0,
               measurements: dict = None,
               size: str = "M",
               skin_tone: str = "Medium",
               gesture: str = "NONE",
               colors: list = None) -> np.ndarray:
        """
        Full AR render pipeline for one frame.

        1. Overlay pants (drawn first so shirt sits on top at waist)
        2. Overlay shirt
        3. Draw HUD

        Returns the composited BGR frame.
        """
        if measurements is None:
            measurements = {}
        if colors is None:
            colors = []

        if landmarks is not None:
            frame = self._overlay_pants(
                frame, landmarks, pants_path,
                pants_offset[0], pants_offset[1], pants_scale
            )
            frame = self._overlay_shirt(
                frame, landmarks, shirt_path,
                shirt_offset[0], shirt_offset[1], shirt_scale
            )

        frame = self._draw_hud(frame, measurements, size, skin_tone, gesture, colors)
        return frame
