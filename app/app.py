"""
app.py
======
AI-Powered Adaptive AR Fashion Assistant with Voice & Gesture Intelligence
==========================================================================

Flask application entry point.

Routes:
  GET  /                          - Landing page
  GET  /tryon/<category>          - Try-on page for a category
  GET  /video_feed/<category>     - MJPEG video stream
  GET  /update_controls           - Keyboard / button control API
  GET  /save_snapshot             - Trigger snapshot from frontend
  GET  /api/recommendations       - JSON: size + colour + occasion recs
  GET  /snapshots                 - Gallery of saved snapshots

Pipeline (per frame in generate_frames):
  1. Capture from webcam then flip (mirror)
  2. PoseAnalyzer.detect()     -> body landmarks
  3. Compute measurements + size + skin tone  (full update every 30 frames)
  4. GestureController.detect()  -> gesture name  (every 2nd frame)
  5. Process gesture / voice queue -> mutate outfit state
  6. AROverlay.render()          -> composited frame
  7. JPEG encode -> yield MJPEG chunk


"""

import os
import json
import threading
import queue

import cv2
from flask import Flask, render_template, Response, request, jsonify, send_from_directory

# Local modules
from modules.pose_analyzer      import PoseAnalyzer
from modules.gesture_controller import GestureController
from modules.voice_assistant    import VoiceAssistant
from modules.outfit_recommender import OutfitRecommender
from modules.ar_overlay         import AROverlay

# Paths
BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR     = os.path.join(BASE_DIR, "models")
SNAPSHOT_DIR  = os.path.join(BASE_DIR, "static", "snapshots")
os.makedirs(MODEL_DIR,    exist_ok=True)
os.makedirs(SNAPSHOT_DIR, exist_ok=True)

# Outfit image folder paths
CATEGORIES = {
    "formal": {
        "shirts": os.path.join(BASE_DIR, "Formal",  "Shirts"),
        "pants" : os.path.join(BASE_DIR, "Formal",  "Pants"),
    },
    "summer": {
        "shirts": os.path.join(BASE_DIR, "Summer", "Shirts"),
        "pants" : os.path.join(BASE_DIR, "Summer", "Pants"),
    },
    "winter": {
        "shirts": os.path.join(BASE_DIR, "Winter", "Shirts"),
        "pants" : os.path.join(BASE_DIR, "Winter", "Pants"),
    },
}

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

# Flask app
app = Flask(__name__)

# Module singletons (initialised once at startup)
pose_analyzer   = PoseAnalyzer(MODEL_DIR)
gesture_ctrl    = GestureController(MODEL_DIR)
recommender     = OutfitRecommender()
ar_overlay      = AROverlay(SNAPSHOT_DIR)
voice_assistant = VoiceAssistant()

# Webcam
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("[app] WARNING: Cannot access webcam. Video feed will be unavailable.")

# Shared mutable state (protected by a lock)
_lock = threading.Lock()

state = {
    "shirt_idx"   : 0,
    "pants_idx"   : 0,
    "shirt_ox"    : 0, "shirt_oy": 0,
    "pants_ox"    : 0, "pants_oy": 0,
    "shirt_scale" : 1.0,
    "pants_scale" : 1.0,
    "size"        : "M",
    "skin_tone"   : "Medium",
    "colors"      : ["White", "Navy Blue", "Coral"],
    "shirts"      : [],
    "pants"       : [],
    "paused"      : False,
    "last_snapshot": None,
    "gesture"     : "NONE",
    "_do_snapshot": False,
}


def _get_outfit_list(folder: str) -> list:
    """Return sorted list of image filenames from a folder."""
    if not os.path.isdir(folder):
        return []
    return sorted(
        f for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in IMG_EXTS
    )


def _handle_action(action: str):
    """Apply a voice or gesture action to the shared state."""
    with _lock:
        shirts = state["shirts"]
        pants  = state["pants"]
        n_s    = max(len(shirts), 1)
        n_p    = max(len(pants),  1)

        if   action == "NEXT_SHIRT":    state["shirt_idx"] = (state["shirt_idx"] + 1) % n_s
        elif action == "PREV_SHIRT":    state["shirt_idx"] = (state["shirt_idx"] - 1) % n_s
        elif action == "NEXT_PANTS":    state["pants_idx"] = (state["pants_idx"] + 1) % n_p
        elif action == "PREV_PANTS":    state["pants_idx"] = (state["pants_idx"] - 1) % n_p
        elif action == "SAVE_SNAPSHOT": state["_do_snapshot"] = True
        elif action == "PAUSE":         state["paused"] = True
        elif action == "RESUME":        state["paused"] = False


def generate_frames(category: str):
    """Generator yielding MJPEG frame chunks for the given clothing category."""
    cat = CATEGORIES.get(category, CATEGORIES["summer"])
    with _lock:
        state["shirts"]    = _get_outfit_list(cat["shirts"])
        state["pants"]     = _get_outfit_list(cat["pants"])
        state["shirt_idx"] = 0
        state["pants_idx"] = 0
        state["_do_snapshot"] = False

    frame_count   = 0
    MEASURE_EVERY = 30
    GESTURE_EVERY = 2

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)

        if state["paused"]:
            cv2.putText(frame, "PAUSED - say 'resume' or press R",
                        (20, frame.shape[0] // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        0.8, (0, 200, 255), 2, cv2.LINE_AA)
            _, buf = cv2.imencode(".jpg", frame)
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n"
            continue

        # Process voice command queue
        try:
            while True:
                action = voice_assistant.action_queue.get_nowait()
                _handle_action(action)
        except queue.Empty:
            pass

        # Pose detection
        ih, iw = frame.shape[:2]
        landmarks    = pose_analyzer.detect(frame)
        measurements = {}

        if landmarks:
            measurements = pose_analyzer.get_measurements(landmarks, ih, iw)
            if frame_count % MEASURE_EVERY == 0:
                with _lock:
                    state["size"]      = pose_analyzer.recommend_size(measurements)
                    state["skin_tone"] = pose_analyzer.get_skin_tone(frame, landmarks, ih, iw)
                    state["colors"]    = pose_analyzer.get_color_recommendations(state["skin_tone"])

        # Gesture detection (every other frame for performance)
        gesture = "NONE"
        if frame_count % GESTURE_EVERY == 0:
            gesture = gesture_ctrl.detect(frame)
            with _lock:
                state["gesture"] = gesture

            if gesture == "SWIPE_RIGHT":
                _handle_action("NEXT_SHIRT")
            elif gesture == "SWIPE_LEFT":
                _handle_action("PREV_SHIRT")
            elif gesture == "THUMBS_UP":
                _handle_action("SAVE_SNAPSHOT")
            elif gesture == "OPEN_PALM":
                with _lock:
                    state["paused"] = not state["paused"]

        # Build clothing file paths
        with _lock:
            shirts = state["shirts"]
            pants  = state["pants"]
            si     = state["shirt_idx"] % max(len(shirts), 1)
            pi     = state["pants_idx"] % max(len(pants),  1)
            shirt_path = os.path.join(cat["shirts"], shirts[si]) if shirts else ""
            pants_path = os.path.join(cat["pants"],  pants[pi])  if pants  else ""
            sx, sy = state["shirt_ox"], state["shirt_oy"]
            px, py = state["pants_ox"], state["pants_oy"]
            ss     = state["shirt_scale"]
            ps     = state["pants_scale"]
            size   = state["size"]
            tone   = state["skin_tone"]
            colors = state["colors"]
            do_snap = state.get("_do_snapshot", False)
            gesture = state["gesture"]

        # AR render
        frame = ar_overlay.render(
            frame, landmarks,
            shirt_path=shirt_path, pants_path=pants_path,
            shirt_offset=(sx, sy),   pants_offset=(px, py),
            shirt_scale=ss,          pants_scale=ps,
            measurements=measurements,
            size=size, skin_tone=tone, gesture=gesture,
            colors=colors,
        )

        # Save snapshot if flagged
        if do_snap:
            fname = ar_overlay.save_snapshot(frame)
            with _lock:
                state["last_snapshot"]  = fname
                state["_do_snapshot"]   = False

        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
               + buf.tobytes() + b"\r\n")

        frame_count += 1


# Flask routes

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/tryon/<category>")
def tryon(category):
    if category not in CATEGORIES:
        category = "summer"
    return render_template("tryon.html", category=category)


@app.route("/video_feed/<category>")
def video_feed(category):
    return Response(
        generate_frames(category),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


@app.route("/update_controls")
def update_controls():
    key = request.args.get("key", "")
    with _lock:
        shirts = state["shirts"]
        pants  = state["pants"]
        n_s    = max(len(shirts), 1)
        n_p    = max(len(pants),  1)

        if   key == "w": state["shirt_oy"] -= 5
        elif key == "s": state["shirt_oy"] += 5
        elif key == "a": state["shirt_ox"] -= 5
        elif key == "d": state["shirt_ox"] += 5
        elif key == "z": state["shirt_scale"] = round(state["shirt_scale"] + 0.05, 2)
        elif key == "x": state["shirt_scale"] = max(0.3, round(state["shirt_scale"] - 0.05, 2))
        elif key == "i": state["pants_oy"] -= 5
        elif key == "k": state["pants_oy"] += 5
        elif key == "j": state["pants_ox"] -= 5
        elif key == "l": state["pants_ox"] += 5
        elif key == "c": state["pants_scale"] = round(state["pants_scale"] + 0.05, 2)
        elif key == "v": state["pants_scale"] = max(0.3, round(state["pants_scale"] - 0.05, 2))
        elif key == "n": state["shirt_idx"] = (state["shirt_idx"] + 1) % n_s
        elif key == "p": state["shirt_idx"] = (state["shirt_idx"] - 1) % n_s
        elif key == "m": state["pants_idx"] = (state["pants_idx"] + 1) % n_p
        elif key == "b": state["pants_idx"] = (state["pants_idx"] - 1) % n_p
        elif key == "r": state["paused"] = not state["paused"]
        elif key == "q": state["_do_snapshot"] = True
        elif key == "0":
            state.update({"shirt_ox":0,"shirt_oy":0,"pants_ox":0,"pants_oy":0,
                          "shirt_scale":1.0,"pants_scale":1.0})
    return "", 200


@app.route("/save_snapshot")
def save_snapshot():
    with _lock:
        state["_do_snapshot"] = True
    return jsonify({"status": "ok"})


@app.route("/api/recommendations")
def api_recommendations():
    with _lock:
        return jsonify({
            "size"      : state["size"],
            "skin_tone" : state["skin_tone"],
            "colors"    : state["colors"],
            "guidance"  : recommender.size_guidance(state["size"]),
        })


@app.route("/snapshots")
def snapshots_page():
    files = sorted(os.listdir(SNAPSHOT_DIR), reverse=True)
    return render_template("snapshots.html", snapshots=files)


@app.route("/static/snapshots/<filename>")
def serve_snapshot(filename):
    return send_from_directory(SNAPSHOT_DIR, filename)


if __name__ == "__main__":
    voice_assistant.start_listening()

    print("\n" + "=" * 60)
    print("  AI-Powered Adaptive AR Fashion Assistant")
    print("  Open http://127.0.0.1:5000 in your browser")
    print("=" * 60 + "\n")

    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
