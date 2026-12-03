import sys
import threading
import time
import os

# Suppress Qt font enumeration warnings on Windows
os.environ["QT_LOGGING_RULES"] = "qt.qpa.fonts=false;qt.qpa.*=false"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import QApplication
from core.config import Config
from core.brain import AIBrain
from core.voice import VoiceEngine
from core.scheduler import BackgroundScheduler
from core.ambient import AmbientCompanion
from modules.pc_control import PCController
from modules.utilities import Utilities
from modules.overlay import DynamicIsland, ScreenScanOverlay, TrayIcon
from modules.command_parser import CommandParser
from modules.settings_ui import open_settings_dialog


TUESDAY_ASCII_BANNER = r"""
                              *$:::::::::::::::::::::::::::::::::::::$$$$$$:::***$$:
             :***%%%%###################%$$$$$$  ::::::::: :::   ::$$$$%####@@@@@@@@#@@@@@@@#####%%**
         :*%#@@@@####%%%%%%%%%%%%%%%%%%####@@@#%                 %#@@@@###%%%%%%%%%%%%%%%%%%%%%###@@@@%**:
      *%*%@@#$*:                            *%@@#              :#@@%*:                             *$@@#***:
    :%% *@@*  $                               *@@#:$$*$$$$$$$$*#@@*                                $ :@@% :$*:
   *%$* #@#     $                              *@@$$$::    $$$%@@*                                $   %@@**$$$:
   $$$$$#@%      $                             *@@$           $@@*                               $    *@#$$$$$:
    $$$$%@%       $$                           %@#            *@@#                              $     *@@$
       *@@%         $                         :@@% $*         *%@@*                           $$$     *@@*
       :@@#         $                         %@@$$$          :$#@#                           $$      *@@*
        #@@:       ::                        *@@$$$             $@@%                                  #@#
        *@@%                                *@@$$                $@@%                                *@@%
         %@@:                              :#@#                   %@@*                               %@@:
         :@@#                             *#@#:                    %@@*                             *@@%
          *@@%                           *@@%:                      %@@%:                          *@@%
           *@@#*                       *#@@$                         *@@@%:                     :*#@@#
            *%@@#%%****::  :::::***%%%#@@%*                           :%@@@#%%****:::::::****%%##@@#*
              :*%##@@@@@@@@@@@@@@@@@##%*:                                *%##@@@@@@@@@@@@@@@@@##%%*:::
              ::::**********************::                           :::::::***************:::::
"""


class Tuesday:
    """Core orchestrator tying together voice, PC control, AI brain, and overlay."""

    def __init__(self):
        print("\033[96m" + TUESDAY_ASCII_BANNER + "\033[0m")
        print("  " + "═" * 70)
        print("   T.U.E.S.D.A.Y  —  Tactical Unified Electronic Systematic Digital Assistant")
        print("  " + "═" * 70 + "\n")

        # Parallel initialization for faster startup
        print("  [1/5] Initializing AI brain...")
        self.brain = AIBrain()

        print("  [2/5] Setting up voice engine...")
        self.voice = VoiceEngine()

        # PC controller and utilities are lightweight — init inline
        print("  [3/5] Loading PC controller...")
        self.pc = PCController()

        print("  [4/5] Preparing utilities...")
        self.utils = Utilities()
        self.utils.set_timer_callback(self._on_timer_fire)

        print("  [5/5] Building command parser...")
        self.parser = CommandParser(self.pc, self.utils, self.brain)

        self.scheduler = BackgroundScheduler()
        self.scheduler.register_callback(self._on_reminder_fire)

        self.ambient = AmbientCompanion(self.brain.memory)
        self.ambient.register_callback(self._on_ambient_alert)

        self._is_active = False
        self._running = True
        self._settings_open = False

        # Pre-compute sleep detection phrases as a tuple for fast any() checks
        self._sleep_phrases = ("go to sleep", "sleep now", "so jao", "bye tuesday", "stop listening")
        # Pre-compute barge-in stop phrases
        self._targeted_stops = ("tuesday stop", "tuesday chup", "tuesday ruko", "tuesday sun",
                                "tuesday meri baat", "stop tuesday", "chup ho jao")
        self._urgent_stops = frozenset({"stop", "ruko", "chup", "shant"})

    def run(self, app: QApplication, overlay: DynamicIsland):
        """Register hotkey, start system tray, and show startup state."""
        self.app = app
        self.overlay = overlay

        self._register_hotkey()

        # Type-to-Tuesday: register text input callback and hotkey
        self.overlay.set_text_submit_callback(self._on_typed_command)
        self.overlay.set_settings_callback(self._open_settings)
        self.parser.set_open_settings_callback(self.overlay.open_settings)
        self._register_type_hotkey()

        self.tray = TrayIcon(
            on_quit=self._quit,
            on_toggle=self._toggle_active_mode,
            on_settings=self.overlay.open_settings,
        )
        self.tray.start()

        greeting = f"{Config.NAME} online. All systems operational."
        print(f"\n  ✓ {greeting}")
        print(f"  ✓ Press [{Config.HOTKEY_MODIFIER} + {Config.HOTKEY_KEY}] for Active Mode")
        print(f"  ✓ Press [Ctrl + `] for Type-to-Tuesday Silent Mode")
        print("  ✓ Right-click the Tray Icon or Dynamic Island for Configuration & Setup\n")

        self.scheduler.start()
        self.ambient.start()
        # Launch initial startup briefing check in background thread
        threading.Thread(target=self._run_startup_sequence, daemon=True).start()

    def _run_startup_sequence(self):
        """Initial run startup prompt: greets user as Sir and asks if they want a quick daily briefing."""
        time.sleep(0.5)
        startup_prompt = "Tuesday online. Would you like to begin your session with a quick briefing, Sir?"
        print(f"  [{Config.NAME}] 🎙️ {startup_prompt}")
        self.overlay.show_status("speaking", startup_prompt)
        self.voice.speak(startup_prompt)

        self.overlay.update_status("listening", "Listening for reply...")
        user_answer = self.voice.listen(timeout=4.5)

        if user_answer:
            ans = user_answer.strip().lower()
            print(f"  You: {ans}")
            affirmative_words = ["yes", "haan", "sure", "briefing", "brief", "chalo", "kar do", "batao", "yeah", "yep", "ha", "bilkul", "start", "ok", "okay"]
            if any(w in ans for w in affirmative_words):
                self.overlay.update_status("thinking", "Preparing daily briefing...")
                self.voice.speak("Preparing your briefing now, Sir.")
                try:
                    from modules.productivity_tools import get_daily_briefing
                    briefing = get_daily_briefing()
                    print(f"  [{Config.NAME}] Daily Briefing:\n{briefing}")
                    self.overlay.update_status("speaking", "Delivering Daily Briefing...")
                    self.voice.speak(briefing)
                except Exception as e:
                    print(f"  [ERROR] Daily briefing error: {e}")

                self.overlay.show_status("sleeping", "Standing by", auto_hide_ms=2000)
                self.voice.speak("Standing by, Sir. Press Right Shift + Enter whenever needed.")
                return

        # If user said no, or silence/timeout:
        self.overlay.show_status("sleeping", "Standing by", auto_hide_ms=2000)
        self.voice.speak("Standing by, Sir.")

    def _register_hotkey(self):
        """Global toggle hotkey (Right Shift + Enter)."""
        import keyboard

        hotkey_combo = f"{Config.HOTKEY_MODIFIER}+{Config.HOTKEY_KEY}"

        def on_hotkey():
            if not self._is_active:
                thread = threading.Thread(target=self._run_active_session, daemon=True)
                thread.start()
            else:
                self._is_active = False

        keyboard.add_hotkey(hotkey_combo, on_hotkey, suppress=True)
        print(f"  ✓ Hotkey registered: {hotkey_combo}")

    def _register_type_hotkey(self):
        """Global hotkey (Ctrl + `) to toggle Type-to-Tuesday silent text input."""
        import keyboard

        def on_type_hotkey():
            if hasattr(self, "overlay") and self.overlay:
                self.overlay.toggle_text_input()

        keyboard.add_hotkey("ctrl+`", on_type_hotkey, suppress=True)
        print("  ✓ Type-to-Tuesday hotkey registered: Ctrl+`")

    def _on_typed_command(self, text: str):
        """Handle typed text input from the Dynamic Island (silent mode)."""
        if not text or not text.strip():
            return
        print(f"  You (typed): {text}")
        thread = threading.Thread(
            target=self._process_typed_command, args=(text,), daemon=True
        )
        thread.start()

    def _process_typed_command(self, user_input: str):
        """Process a typed command through parser + brain, respond silently via overlay."""
        self.overlay.update_status("thinking", f'"{user_input}"')

        # Check local fast-path commands first
        direct_result = self.parser.try_parse(user_input)

        if direct_result:
            response = direct_result
            print(f"  {Config.NAME} [local]: {response}")
        else:
            # Pass through to agentic brain (no streaming TTS for typed mode)
            response = self.brain.think(
                user_input,
                on_status=lambda s: self.overlay.update_status("thinking", s),
            )
            print(f"  {Config.NAME}: {response}")

        # Show response in overlay without speaking (silent mode)
        self.overlay.show_status("ready", response, auto_hide_ms=8000)

    def _toggle_active_mode(self):
        """Toggle active listening from system tray."""
        if self._is_active:
            self._is_active = False
        else:
            thread = threading.Thread(target=self._run_active_session, daemon=True)
            thread.start()

    def _run_active_session(self):
        """Active listening loop: stays open until 5 seconds of silence."""
        if self._is_active:
            return
        self._is_active = True

        print(f"\n  [{Config.NAME}] 🎙️ Active Mode engaged — listening continuously...")
        self.overlay.show_status("listening", "Listening...")

        silence_count = 0

        try:
            while self._is_active and self._running:
                self.overlay.update_status("listening", "Listening...")

                user_input = self.voice.listen(
                    timeout=5.0,
                    on_partial=lambda s: self.overlay.update_status(s.lower(), s),
                )

                if not user_input:
                    silence_count += 1
                    if silence_count >= 1:
                        print(f"  [{Config.NAME}] Silence detected. Going to sleep.")
                        self.overlay.show_status("sleeping", "Going to sleep...", auto_hide_ms=1200)
                        break
                    continue

                silence_count = 0
                user_input = user_input.strip()
                print(f"  You: {user_input}")

                if any(x in user_input.lower() for x in self._sleep_phrases):
                    response = "Standing by boss. Call me when needed."
                    print(f"  {Config.NAME}: {response}")
                    self.overlay.update_status("speaking", response)
                    self.voice.speak(response)
                    self.overlay.show_status("sleeping", "Asleep", auto_hide_ms=1500)
                    break

                self.overlay.update_status("thinking", f'"{user_input}"')

                # Check local fast-path commands first
                direct_result = self.parser.try_parse(user_input)

                if direct_result:
                    response = direct_result
                    print(f"  {Config.NAME} [local]: {response}")
                    interrupted_text = self._speak_with_bargein(response)
                else:
                    # Pass through to agentic brain with Real-Time Streaming TTS
                    self.voice.start_speech_stream()

                    def _on_chunk(sentence_chunk: str):
                        self.overlay.update_status("speaking", sentence_chunk)
                        self.voice.speak_stream_chunk(sentence_chunk)

                    response = self.brain.think(
                        user_input,
                        on_status=lambda s: self.overlay.update_status("thinking", s),
                        on_sentence=_on_chunk,
                    )
                    print(f"  {Config.NAME}: {response}")
                    self.voice.finish_speech_stream(wait=False)

                    # Monitor for real-time barge-in while streaming sentences finish playing
                    interrupted_text = self._wait_for_speech_with_bargein()

                if interrupted_text:
                    print(f"  You (Interrupted): {interrupted_text}")
                    user_input = interrupted_text
                    continue

                time.sleep(0.2)

        except Exception as e:
            print(f"  [ERROR] {e}")
            self.overlay.show_status("error", f"Error: {str(e)[:45]}", auto_hide_ms=2500)
        finally:
            self._is_active = False
            time.sleep(0.5)
            self.overlay.hide_bar()
            print(f"  [{Config.NAME}] 💤 Sleep mode. Press Right Shift + Enter to wake.")

    def _classify_bargein(self, heard: str):
        """Classify heard text during barge-in. Returns (should_interrupt, result_text_or_None)."""
        is_targeted_stop = any(k in heard for k in self._targeted_stops)
        is_new_tuesday_query = heard.startswith("tuesday") or "tuesday " in heard
        is_urgent_stop = heard in self._urgent_stops

        if is_targeted_stop or is_new_tuesday_query or is_urgent_stop:
            print(f"\n  [{Config.NAME}] 🛑 Intentional interruption detected: '{heard}'")
            self.voice.stop_speaking()

            if (is_targeted_stop or is_urgent_stop) and len(heard.split()) <= 2:
                return True, "Standing by."

            clean_query = heard.replace("tuesday", "").strip()
            return True, (clean_query or heard)

        return False, None

    def _wait_for_speech_with_bargein(self):
        """Monitors mic while streaming sentences finish playing out loud."""
        import speech_recognition as sr
        try:
            with sr.Microphone() as source:
                while self.voice.is_speaking:
                    try:
                        self.voice.recognizer.energy_threshold = 450
                        audio = self.voice.recognizer.listen(source, timeout=0.4, phrase_time_limit=4.0)

                        heard = self.voice.recognizer.recognize_google(
                            audio, language=Config.VOICE_LANGUAGE
                        ).strip().lower()

                        interrupted, result = self._classify_bargein(heard)
                        if interrupted:
                            return result
                    except (sr.WaitTimeoutError, sr.UnknownValueError):
                        continue
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            self.voice.recognizer.energy_threshold = 300

        return None

    def _speak_with_bargein(self, response: str):
        """Speaks in a background thread while monitoring mic for intentional interruption."""
        import speech_recognition as sr

        self.overlay.update_status("speaking", response)
        speak_thread = threading.Thread(target=self.voice.speak, args=(response,), daemon=True)
        speak_thread.start()

        try:
            with sr.Microphone() as source:
                while speak_thread.is_alive():
                    try:
                        self.voice.recognizer.energy_threshold = 450
                        audio = self.voice.recognizer.listen(source, timeout=0.5, phrase_time_limit=4.0)

                        heard = self.voice.recognizer.recognize_google(
                            audio, language=Config.VOICE_LANGUAGE
                        ).strip().lower()

                        interrupted, result = self._classify_bargein(heard)
                        if interrupted:
                            speak_thread.join(timeout=0.6)
                            return result
                    except (sr.WaitTimeoutError, sr.UnknownValueError):
                        continue
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            self.voice.recognizer.energy_threshold = 300

        speak_thread.join()
        return None

    def _on_timer_fire(self, message: str):
        """Handle background timer callback."""
        print(f"  {Config.NAME}: {message}")
        self.overlay.show_status("ready", message, auto_hide_ms=4000)
        self.voice.speak_async(message)

    def _on_reminder_fire(self, title: str, recurring: str):
        """Handle due persistent reminder from background scheduler."""
        msg = f"Reminder: {title}"
        print(f"\n[Scheduler] ⏰ {msg}")
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.show_status("alert", f"⏰ {msg}", auto_hide_ms=6000)
        rec_tag = " (Daily)" if recurring == "daily" else (" (Weekly)" if recurring == "weekly" else "")
        self.voice.speak_async(f"Sir, aapka reminder hai: {title}{rec_tag}")

    def _on_ambient_alert(self, alert_type: str, message: str):
        """Handle proactive ambient companion nudges (work break, battery, schedule, habits, meeting)."""
        print(f"\n[Ambient:{alert_type}] {message}")
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.show_status("alert", message, auto_hide_ms=6500)
        # During meeting mode, show overlay but suppress spoken voice output
        if alert_type == "meeting_mode":
            # Meeting enter/exit notifications always speak
            if not self._is_active and not self.voice.is_speaking:
                self.voice.speak_async(message)
        elif not self._is_active and not self.voice.is_speaking:
            # Suppress voice during active meeting (silent overlay only)
            if hasattr(self, "ambient") and self.ambient.is_in_meeting:
                return
            self.voice.speak_async(message)

    def _open_settings(self):
        """Open the Configuration & Setup dialog on the Qt main thread."""
        if self._settings_open:
            return
        self._settings_open = True
        try:
            open_settings_dialog(
                parent=self.overlay if hasattr(self, "overlay") else None,
                is_first_run=False,
                on_saved=self._on_settings_saved,
            )
        finally:
            self._settings_open = False

    def _on_settings_saved(self):
        """Apply updated Config settings live without restarting."""
        self.brain.reload_client()
        self.voice.reload_settings()
        if hasattr(self, "overlay") and self.overlay:
            self.overlay.show_status("ready", "Settings saved & applied", auto_hide_ms=2500)
        print(f"  [{Config.NAME}] ✓ Configuration updated and applied live.")

    def _quit(self):
        """Clean shutdown."""
        self._running = False
        self._is_active = False
        self.scheduler.stop()
        self.ambient.stop()
        self.voice.speak("Shutting down. Goodbye.")
        print(f"\n  {Config.NAME} shutting down...")
        self.tray.stop()
        self.app.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    force_setup = "--setup" in sys.argv or "--config" in sys.argv
    needs_setup = Config.needs_initial_setup()
    if force_setup or needs_setup:
        open_settings_dialog(is_first_run=needs_setup)

    overlay = DynamicIsland()
    scan_overlay = ScreenScanOverlay()
    tuesday = Tuesday()
    tuesday.run(app, overlay)

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
