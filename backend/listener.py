import time
import threading
import io
import wave
import speech_recognition as sr

from backend.commands import parse_and_execute
from backend.voice_id import verify_voice, PROFILE_PATH
from backend.tts import speak
from backend.notification import show_notification

class BackgroundVoiceListener:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        # Adjust energy threshold and dynamic listening parameters
        self.recognizer.energy_threshold = 300
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.8
        
        self.is_running = False
        self.thread = None
        self._stop_event = threading.Event()
        self.wake_words = ["ultra", "altra", "oltra", "antra", "oltr", "altr"]
        self.last_status = "Initialized"

    def start(self):
        """Starts the background voice listener thread."""
        if self.is_running:
            return
        self.is_running = True
        self._stop_event.clear()
        self.thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.thread.start()
        self.last_status = "Listening system-wide for 'Ultra'"
        print("[ULTRA Listener] Background system-wide voice mode STARTED. Say 'Ultra' on any screen!")

    def stop(self):
        """Stops the background voice listener thread."""
        if not self.is_running:
            return
        self.is_running = False
        self._stop_event.set()
        self.last_status = "Stopped"
        print("[ULTRA Listener] Background voice mode STOPPED.")

    def _listen_loop(self):
        """Main listening loop running continuously in background."""
        while not self._stop_event.is_set():
            try:
                with sr.Microphone() as source:
                    # Calibrate for ambient noise on start/periodically
                    self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    print("[ULTRA Listener] Listening on system microphone...")
                    
                    while not self._stop_event.is_set():
                        try:
                            # Listen for speech phrase
                            audio = self.recognizer.listen(source, timeout=3, phrase_time_limit=8)
                            self._process_audio(audio)
                        except sr.WaitTimeoutError:
                            continue
                        except Exception as e:
                            print(f"[ULTRA Listener Loop Error] {e}")
                            time.sleep(0.5)
            except Exception as mic_err:
                print(f"[ULTRA Listener Mic Error] {mic_err}. Retrying in 3s...")
                time.sleep(3)

    def _process_audio(self, audio):
        """Processes captured audio snippet, checks for wake word 'Ultra', and executes commands."""
        try:
            # Perform speech-to-text using Google Speech Recognition API
            transcript = self.recognizer.recognize_google(audio).strip()
            print(f"[ULTRA Listener Heard] '{transcript}'")
            
            transcript_lower = transcript.lower()
            
            # Check if any wake word is present
            wake_word_detected = False
            command_text = ""
            
            for w in self.wake_words:
                if w in transcript_lower:
                    wake_word_detected = True
                    # Extract text after wake word
                    idx = transcript_lower.find(w)
                    command_text = transcript[idx + len(w):].strip(" ,.!")
                    break
                    
            if not wake_word_detected:
                return

            print(f"[ULTRA Wake Word Triggered!] Command: '{command_text}'")
            
            # If prompt was just "Ultra", speak acknowledgment and capture next sentence
            if not command_text:
                speak("Yes? I am listening.")
                show_notification("Ultra Assistant", "Listening for your command...")
                return

            # Perform Voice ID check if voice profile is enrolled
            try:
                wav_bytes = audio.get_wav_data()
                verify_res = verify_voice(wav_bytes)
                if verify_res.get("enrolled", False) and not verify_res.get("verified", False):
                    msg = "Access denied. Speaker voice print does not match enrolled profile."
                    print(f"[ULTRA Security] {msg}")
                    speak("Access denied. Speaker voice print does not match enrolled profile.")
                    show_notification("Ultra Security Alert", msg)
                    return
            except Exception as v_err:
                print(f"[ULTRA Voice ID Check Warning] {v_err}")

            # Execute command via Ultra command dispatcher
            res = parse_and_execute(command_text)
            message = res.get("message", "Command executed.")
            
            # Ensure URL navigation opens target site in browser
            target_url = res.get("url") or (res.get("data") if res.get("action") == "navigate_url" else None)
            if target_url and (str(target_url).startswith("http://") or str(target_url).startswith("https://")):
                import webbrowser
                webbrowser.open(str(target_url))

            # Speak output audibly & display system notification toast
            speak(message)
            show_notification("Ultra Assistant", message)
            
        except sr.UnknownValueError:
            # Speech was unintelligible
            pass
        except sr.RequestError as e:
            print(f"[ULTRA Listener Request Error] Could not request STT service: {e}")
        except Exception as e:
            print(f"[ULTRA Listener Processing Error] {e}")

# Global instance
listener_instance = BackgroundVoiceListener()
