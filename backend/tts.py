import threading
import queue
import pyttsx3

# Thread-safe speech queue
_speech_queue = queue.Queue()
_tts_thread = None
_stop_event = threading.Event()

def _tts_worker():
    """Background worker thread processing TTS queue items via pyttsx3/SAPI5."""
    try:
        engine = pyttsx3.init()
        # Configure voice speed and volume for clear assistant output
        engine.setProperty("rate", 175)
        engine.setProperty("volume", 1.0)
        
        # Set a female or clear voice if available
        voices = engine.getProperty("voices")
        for voice in voices:
            if "zira" in voice.name.lower() or "female" in voice.name.lower():
                engine.setProperty("voice", voice.id)
                break
    except Exception as e:
        print(f"[TTS Error] Engine init failed: {e}")
        engine = None

    while not _stop_event.is_set():
        try:
            text = _speech_queue.get(timeout=0.5)
            if text and engine:
                try:
                    engine.say(text)
                    engine.runAndWait()
                except Exception as ex:
                    print(f"[TTS Error] Speech playback error: {ex}")
            _speech_queue.task_done()
        except queue.Empty:
            continue

def speak(text: str):
    """
    Enqueues text for spoken voice feedback. Non-blocking call.
    """
    global _tts_thread
    if not text or not text.strip():
        return
        
    if _tts_thread is None or not _tts_thread.is_alive():
        _stop_event.clear()
        _tts_thread = threading.Thread(target=_tts_worker, daemon=True)
        _tts_thread.start()
        
    _speech_queue.put(text.strip())

def stop_tts():
    """Stops the TTS worker thread."""
    _stop_event.set()
