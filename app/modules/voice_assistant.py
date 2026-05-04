"""
voice_assistant.py
==================
Multilingual Voice Command Recogniser and Text-to-Speech Engine

Supports English (en-IN) and Tamil (ta-IN) voice commands via
Google Cloud Speech Recognition (SpeechRecognition library).
Responds verbally using pyttsx3 (offline TTS engine).

Recognised Commands (English + Tamil equivalents):
  next shirt  / அடுத்த சட்டை     → NEXT_SHIRT
  prev shirt  / முந்தைய சட்டை    → PREV_SHIRT
  next pants  / அடுத்த பேண்ட்    → NEXT_PANTS
  prev pants  / முந்தைய பேண்ட்   → PREV_PANTS
  save photo  / படம் சேமி        → SAVE_SNAPSHOT
  pause       / நிறுத்து         → PAUSE
  resume      / தொடர்            → RESUME
  formal      / ஃபார்மல்          → CATEGORY_FORMAL
  summer      / கோடை             → CATEGORY_SUMMER
  winter      / குளிர்           → CATEGORY_WINTER

Architecture:
  VoiceAssistant runs in its own daemon thread (start_listening()).
  Detected actions are queued via a thread-safe action_queue.


"""

import queue
import threading

import pyttsx3
import speech_recognition as sr

# ──────────────────────────────────────────────────────────────────────────────
# Command → Action mapping  (English keywords)
# ──────────────────────────────────────────────────────────────────────────────
ENGLISH_COMMANDS = {
    "next shirt":    "NEXT_SHIRT",
    "previous shirt":"PREV_SHIRT",
    "prev shirt":    "PREV_SHIRT",
    "next pants":    "NEXT_PANTS",
    "previous pants":"PREV_PANTS",
    "prev pants":    "PREV_PANTS",
    "save photo":    "SAVE_SNAPSHOT",
    "save":          "SAVE_SNAPSHOT",
    "snapshot":      "SAVE_SNAPSHOT",
    "pause":         "PAUSE",
    "stop":          "PAUSE",
    "resume":        "RESUME",
    "continue":      "RESUME",
    "formal":        "CATEGORY_FORMAL",
    "summer":        "CATEGORY_SUMMER",
    "winter":        "CATEGORY_WINTER",
    "casual":        "CATEGORY_SUMMER",
}

# Tamil transliteration / unicode → Action mapping
# Google Speech Recognition returns Tamil in Unicode when using ta-IN
TAMIL_COMMANDS = {
    "அடுத்த சட்டை":   "NEXT_SHIRT",
    "முந்தைய சட்டை":  "PREV_SHIRT",
    "அடுத்த பேண்ட்":  "NEXT_PANTS",
    "முந்தைய பேண்ட்": "PREV_PANTS",
    "படம் சேமி":      "SAVE_SNAPSHOT",
    "நிறுத்து":       "PAUSE",
    "தொடர்":          "RESUME",
    "ஃபார்மல்":        "CATEGORY_FORMAL",
    "கோடை":           "CATEGORY_SUMMER",
    "குளிர்":         "CATEGORY_WINTER",
}

# Spoken feedback responses
RESPONSES = {
    "NEXT_SHIRT":       "Next shirt selected.",
    "PREV_SHIRT":       "Previous shirt selected.",
    "NEXT_PANTS":       "Next pants selected.",
    "PREV_PANTS":       "Previous pants selected.",
    "SAVE_SNAPSHOT":    "Outfit snapshot saved.",
    "PAUSE":            "Camera paused.",
    "RESUME":           "Camera resumed.",
    "CATEGORY_FORMAL":  "Switching to formal category.",
    "CATEGORY_SUMMER":  "Switching to summer category.",
    "CATEGORY_WINTER":  "Switching to winter category.",
}


class VoiceAssistant:
    """
    Background voice recogniser + TTS engine.

    After calling start_listening(), the assistant continuously listens on
    the default microphone and pushes recognised actions onto action_queue.

    Example:
        va = VoiceAssistant()
        va.start_listening()

        # In the main loop:
        try:
            action = va.action_queue.get_nowait()
            handle(action)
        except queue.Empty:
            pass
    """

    def __init__(self):
        self.action_queue = queue.Queue()
        self._running     = False

        # Initialise TTS engine
        try:
            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", 170)      # words per minute
            self._tts_available = True
        except Exception as e:
            print(f"[VoiceAssistant] TTS init failed: {e}")
            self._tts_available = False

        # Initialise speech recogniser
        self._recogniser = sr.Recognizer()
        self._recogniser.energy_threshold = 3000
        self._recogniser.dynamic_energy_threshold = True

        print("[VoiceAssistant] Initialised ✓")

    # ── Private helpers ────────────────────────────────────────────────────────

    def _parse_command(self, text: str) -> str | None:
        """
        Match a recognised text string against English and Tamil command tables.
        Returns the action string (e.g. 'NEXT_SHIRT') or None if unmatched.
        """
        lower = text.lower().strip()

        # English keyword scan
        for keyword, action in ENGLISH_COMMANDS.items():
            if keyword in lower:
                return action

        # Tamil keyword scan (exact substring match)
        for keyword, action in TAMIL_COMMANDS.items():
            if keyword in text:
                return action

        return None

    def _speak(self, text: str):
        """Speak the given text in a separate thread to avoid blocking."""
        if not self._tts_available:
            return
        def _run():
            try:
                self._engine.say(text)
                self._engine.runAndWait()
            except RuntimeError:
                # pyttsx3 raises 'run loop already started' if called re-entrantly;
                # reinitialise the engine so the next call works cleanly.
                try:
                    import pyttsx3
                    self._engine = pyttsx3.init()
                except Exception:
                    self._tts_available = False
        threading.Thread(target=_run, daemon=True).start()

    def _listen_loop(self):
        """
        Continuous listening loop executed in a daemon thread.
        Tries English first; falls back to Tamil if recognition fails.
        """
        mic = sr.Microphone()
        print("[VoiceAssistant] Listening for commands (English + Tamil)…")

        while self._running:
            try:
                with mic as source:
                    self._recogniser.adjust_for_ambient_noise(source, duration=0.4)
                    audio = self._recogniser.listen(source, timeout=4, phrase_time_limit=5)

                # Attempt English recognition
                action = None
                try:
                    text   = self._recogniser.recognize_google(audio, language="en-IN")
                    print(f"[VoiceAssistant] English → '{text}'")
                    action = self._parse_command(text)
                except sr.UnknownValueError:
                    pass

                # Fallback to Tamil if English produced no action
                if action is None:
                    try:
                        text   = self._recogniser.recognize_google(audio, language="ta-IN")
                        print(f"[VoiceAssistant] Tamil  → '{text}'")
                        action = self._parse_command(text)
                    except sr.UnknownValueError:
                        pass

                if action:
                    self.action_queue.put(action)
                    self._speak(RESPONSES.get(action, "Done."))

            except sr.WaitTimeoutError:
                pass   # No speech detected within timeout – try again
            except sr.RequestError as e:
                print(f"[VoiceAssistant] Network error: {e}")
            except Exception as e:
                print(f"[VoiceAssistant] Error: {e}")

    # ── Public API ─────────────────────────────────────────────────────────────

    def start_listening(self):
        """Start the background listening thread."""
        if self._running:
            return
        self._running = True
        thread = threading.Thread(target=self._listen_loop, daemon=True)
        thread.start()
        print("[VoiceAssistant] Background thread started.")

    def stop_listening(self):
        """Signal the listening thread to stop."""
        self._running = False
