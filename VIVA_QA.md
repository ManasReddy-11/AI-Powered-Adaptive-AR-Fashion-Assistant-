# Viva Questions & Answers
## AI-Powered Adaptive AR Fashion Assistant with Voice & Gesture Intelligence
### Manas Reddy & Gokulnath | B.Tech CSE Core | SRM University

---

## SECTION 1 — Core Concepts

---

**Q1. What is Augmented Reality? How is it different from Virtual Reality?**

> Augmented Reality (AR) superimposes digital objects onto the real world in real time, while the user still perceives their actual environment. Virtual Reality (VR) completely replaces the real environment with a simulated one.  
> In our project, we use AR because the user needs to see their own body with virtual clothes overlaid — we are augmenting reality, not replacing it.

---

**Q2. What is alpha blending and why is it used in this project?**

> Alpha blending is a compositing technique that combines two images using a transparency coefficient (alpha). The formula is:
>
> `result = (1 - α) × background + α × overlay`
>
> In our project, clothing images are stored as PNG files with an alpha channel (RGBA). When we overlay a shirt onto the camera feed, we use the alpha channel as a per-pixel mask so only the garment pixels appear and the background of the garment image is invisible.

---

**Q3. What is MediaPipe and how does the Pose Landmarker work?**

> MediaPipe is an open-source ML framework by Google. The Pose Landmarker uses a two-stage pipeline:
> 1. **Pose detection** – locates a bounding region containing a person using a lightweight BlazePose detector
> 2. **Landmark estimation** – runs a regression network within the ROI to predict 33 normalised (x,y,z,visibility) keypoints
>
> We use the **Tasks API** (v0.10+) which replaced the deprecated `solutions` API. In IMAGE running mode, the model processes each frame independently.

---

**Q4. How does the size recommendation work?**

> We use the shoulder width as the primary body measurement signal:
> 1. Extract left shoulder (landmark 11) and right shoulder (landmark 12) pixel coordinates
> 2. Compute absolute pixel distance: `shoulder_w = |ls_x - rs_x|`
> 3. Normalise by frame width: `rel = shoulder_w / frame_width`
> 4. Map to size:
>    - rel < 0.22 → **S**
>    - 0.22 ≤ rel < 0.32 → **M**
>    - rel ≥ 0.32 → **L**
>
> Normalisation makes the measurement independent of distance from the camera.

---

**Q5. How is skin tone detected?**

> We sample a 24×24 pixel patch from the region just below the nose (approximately the cheek/chin area) using the nose landmark coordinates. We compute the mean pixel brightness across all three channels (BGR). The brightness value is then threshold-mapped:
>
> - brightness > 190 → Light
> - 150–190 → Medium
> - 105–150 → Olive
> - < 105 → Dark
>
> This maps to curated colour palettes based on colour theory (contrast and visual harmony principles).

---

**Q6. Explain the gesture recognition pipeline.**

> The GestureController uses MediaPipe Hand Landmarker which provides 21 hand keypoints per hand:
>
> **Static pose classification:**
> - **Finger extension check:** A finger is considered extended if `tip.y < pip.y` (tip is above PIP joint in image coordinates where y increases downward)
> - **Thumbs Up:** thumb extended (via x-coordinate relative to index MCP), all other fingers curled
> - **Open Palm:** all four fingers extended
> - **Peace sign:** index + middle extended, ring + pinky curled
>
> **Dynamic swipe detection:**
> - Track wrist x-coordinate over a 12-frame rolling window
> - If `wrist_hist[-1] - wrist_hist[0] > 0.10` → SWIPE_RIGHT
> - If delta < -0.10 → SWIPE_LEFT
>
> A 15-frame cooldown prevents repeated firing.

---

**Q7. How does the voice recognition support Tamil?**

> We use the **SpeechRecognition** library which calls Google's Speech Recognition API. The API supports multiple languages via BCP-47 language codes:
> - English (Indian): `language="en-IN"`
> - Tamil: `language="ta-IN"`
>
> Our system first attempts English recognition. If no command is matched, it retries with `ta-IN`. Google returns Tamil in Unicode (Brahmic script), and we do direct substring matching against a Tamil command dictionary.

---

**Q8. Why is the voice listening in a separate thread?**

> OpenCV's video capture and frame processing occupy the main thread continuously at ~20–30 fps. If voice listening (blocking I/O) were in the same thread, the video feed would freeze while waiting for speech input.  
>
> By running `VoiceAssistant` in a **daemon thread**, audio listening happens in parallel. Commands are communicated via a **thread-safe `queue.Queue`**, which the main pipeline checks each frame using `get_nowait()`.

---

**Q9. What is MJPEG streaming and how does Flask implement it?**

> MJPEG (Motion JPEG) is a video format where each frame is independently compressed as a JPEG image. Unlike H.264, there is no inter-frame compression.
>
> Flask implements it using a **generator function** and a `Response` object with:
> ```
> mimetype="multipart/x-mixed-replace; boundary=frame"
> ```
> The generator yields byte chunks in the format:
> ```
> --frame\r\nContent-Type: image/jpeg\r\n\r\n<jpeg_bytes>\r\n
> ```
> The browser renders each JPEG as it arrives, creating the illusion of a video stream.

---

**Q10. What is the difference between the old MediaPipe solutions API and the new Tasks API?**

> **Old API (solutions):**
> ```python
> mp_pose = mp.solutions.pose
> pose = mp_pose.Pose(...)
> results = pose.process(frame)
> ```
>
> **New Tasks API (v0.10+):**
> ```python
> options = mp_vision.PoseLandmarkerOptions(...)
> landmarker = mp_vision.PoseLandmarker.create_from_options(options)
> result = landmarker.detect(mp_image)
> ```
>
> The Tasks API is more explicit about running modes (IMAGE / VIDEO / LIVE_STREAM), is the officially supported API, and allows finer-grained control over confidence thresholds and model paths.

---

## SECTION 2 — Architecture & Design

---

**Q11. Why did you use a modular architecture?**

> Modular architecture separates concerns: each module has a single responsibility.
> - `pose_analyzer.py` only handles body detection
> - `gesture_controller.py` only handles hand gestures
> - `voice_assistant.py` only handles audio I/O
> - `ar_overlay.py` only handles rendering
>
> Benefits: easier debugging, independent testing, team parallelism, and cleaner academic presentation.

---

**Q12. How do you prevent race conditions between the video thread and voice thread?**

> We use a `threading.Lock()` (`_lock`) that protects all reads and writes to the shared `state` dictionary. Every access to `state` is wrapped in a `with _lock:` block, ensuring mutual exclusion. The voice thread only writes to `state` via `_handle_action()`, which also uses the lock.

---

**Q13. What optimisations did you make for performance?**

> 1. **Measurement update throttling:** Body measurements and skin tone are recomputed every 30 frames (not every frame). Pose detection still runs every frame for smooth overlay.
> 2. **Gesture throttling:** Gesture detection runs every 2nd frame, halving the hand model inference calls.
> 3. **JPEG quality:** Output frames are encoded at 80% quality, balancing visual quality and bandwidth.
> 4. **Single-person mode:** `num_poses=1` prevents the pose model from searching for multiple people.
> 5. **Lightweight models:** Using the "lite" variant of the pose landmarker (~4 MB vs ~29 MB for full).

---

**Q14. How is the garment anchored to the body when the person moves?**

> The garment position is computed **every frame** from fresh landmark coordinates:
> ```python
> shirt_w = abs(ls_x - rs_x) * FIXED_RATIO * scale
> top_x   = min(ls_x, rs_x) - 0.15 * shirt_w + offset_x
> top_y   = min(ls_y, rs_y) - 0.18 * shirt_h + offset_y
> ```
> Since `ls` (left shoulder) and `rs` (right shoulder) are updated every frame by MediaPipe, the garment follows the body in real time.

---

**Q15. Why do you use PNG images for clothing instead of other formats?**

> PNG supports an **alpha channel** (RGBA), which encodes per-pixel transparency. For clothing overlays, we need the garment to appear on the body while the background of the clothing image is fully transparent. JPEG does not support alpha channels, so it would leave a white/coloured background around the garment.

---

## SECTION 3 — Advanced Topics

---

**Q16. What are the limitations of your size estimation approach?**

> 1. **Camera angle dependency** – the algorithm assumes a roughly frontal view. Side profiles will produce inaccurate shoulder width estimates.
> 2. **Clothing calibration** – thresholds (0.22, 0.32) were empirically derived for specific webcam distances. Very different setups may need recalibration.
> 3. **Single measurement** – only shoulder width is used. A more robust system would combine hip width, torso height, and actual cm conversion (requiring known reference distances).
> 4. **Outlier sensitivity** – poor lighting can cause landmark detection failures, producing zero measurements.

---

**Q17. How could you improve skin tone detection?**

> 1. Use **multiple patches** (cheeks, inner arm, neck) and average them for robustness.
> 2. Convert to **LAB colour space** and use the 'L' channel (perceptual lightness) instead of raw RGB brightness.
> 3. Apply **face detection** first to isolate the skin region precisely, avoiding hair and background.
> 4. Use a **trained classifier** (e.g., Monk Skin Tone scale with SVM or CNN) for more nuanced categorisation.

---

**Q18. How does the system handle the case where no person is detected?**

> The `pose_analyzer.detect()` method returns `None` if no landmarks are found. In `generate_frames()`, we check:
> ```python
> landmarks = pose_analyzer.detect(frame)
> if landmarks:
>     measurements = ...
> ```
> If `landmarks is None`, `ar_overlay.render()` is still called but with `landmarks=None`, in which case the overlay step is skipped and only the HUD is drawn (showing the last known size/tone).

---

**Q19. Can this system work on mobile devices?**

> The current implementation uses Python/Flask and runs on a server (laptop/desktop). For mobile deployment, we would need to:
> 1. Port to **Flutter** + MediaPipe's on-device inference (TFLite models)
> 2. Or build a React Native app that streams video to the Flask server
> 3. The MediaPipe Tasks API has official support for iOS and Android via their respective SDKs

---

**Q20. What is the role of FIXED_RATIO in the overlay calculation?**

> `FIXED_RATIO = 320 / 200 = 1.6`
>
> The shoulder pixel distance typically represents about 1/1.6th of the shirt width (shirts extend beyond just the shoulder joint to the arm). The fixed ratio empirically scales up the shirt width so it covers the full torso width including the arms.  
>
> This ratio was derived by measuring how many times wider a typical shirt image is compared to the inter-shoulder distance in pixel space.

---

## SECTION 4 — Project Specific

---

**Q21. What error did you encounter with MediaPipe and how did you fix it?**

> When upgrading to MediaPipe 0.10.35 (Python 3.13), the `solutions` API was removed. The error was:
> ```
> AttributeError: module 'mediapipe' has no attribute 'solutions'
> ```
> We fixed this by migrating to the Tasks API, which requires:
> 1. Downloading a `.task` model file (pose_landmarker_lite.task)
> 2. Using `PoseLandmarkerOptions` with `BaseOptions(model_asset_path=...)`
> 3. Using `PoseLandmarker.create_from_options()` for inference

---

**Q22. Why did you choose Flask over Django for this project?**

> Flask is a micro-framework that is lightweight and requires minimal boilerplate. For this project:
> - We only need a few routes (/, /tryon, /video_feed, /api)
> - Flask's `Response` with a generator function makes MJPEG streaming trivial
> - Django's ORM and admin panel would add unnecessary complexity
> - Flask is easier to explain and debug in a viva context

---

**Q23. How many outfit images are needed for the system to work?**

> The system works with **at least 1 image per category** (1 shirt + 1 pants in each of Formal, Summer, Winter). The clothing images must be:
> - **Transparent PNG** (RGBA, 4 channels)
> - Oriented frontally (the shirt viewed from the front)
> - The garment should fill most of the image height

---

**Q24. What happens if PyAudio is not installed?**

> The `VoiceAssistant.__init__()` initialises `sr.Recognizer()` without requiring PyAudio. The error only occurs when `sr.Microphone()` is called inside the listening thread. Since the thread is a daemon thread, the error is caught with `except Exception as e: print(e)` and the thread terminates gracefully. The rest of the application (video, gestures, keyboard, buttons) continues to work normally — only voice input is unavailable.

---

**Q25. How would you add a new clothing category (e.g., "ethnic")?**

> 1. Create folders: `app/Ethnic/Shirts/` and `app/Ethnic/Pants/`
> 2. Add PNG images to these folders
> 3. In `app.py`, add to the `CATEGORIES` dict:
>    ```python
>    "ethnic": {
>        "shirts": os.path.join(BASE_DIR, "Ethnic", "Shirts"),
>        "pants":  os.path.join(BASE_DIR, "Ethnic", "Pants"),
>    }
>    ```
> 4. Add a route and a card in `index.html`:
>    ```html
>    <a href="/tryon/ethnic" class="cat-card ethnic">...</a>
>    ```

---

*Prepared by Manas Reddy & Gokulnath | B.Tech CSE Core | SRM University | 2025–2026*
