"""
QUANTIX ULTIMATE - Stage 13.1
voice_pc.py - control the laptop by voice (no webcam, no QUANTIX window needed).

    ..\\.venv\\Scripts\\python.exe voice_pc.py        (or double-click ..\\START_VOICE.bat)

PUSH-TO-TALK: HOLD Right Ctrl (or Right Alt, or F9), say the command, let go.
No wake word, and nothing happens while the key is up (no accidental commands).
Talk normally: "open chrome", "please scroll down a bit", "can you go back",
"louder", "next song", "type" (Windows voice typing for any sentence).
Uses Windows' own offline speech recogniser. Ctrl+C or close the window to stop.
"""

import sys
import time

import config
from pc_control import PCLink
from voice import PHRASES, VoiceControl

GROUPS = [
    ("Apps", ["open chrome", "open youtube", "open gmail", "open whatsapp", "open spotify", "open word",
              "open excel", "open vs code", "open files", "open notepad", "go to google"]),
    ("Mouse", ["click", "double click", "right click", "mouse up", "mouse far left", "mouse center",
               "scroll down", "scroll up", "page down", "go to top"]),
    ("Typing", ["type", "send", "enter", "backspace", "select all", "copy", "paste", "undo", "save"]),
    ("Browser", ["new tab", "close tab", "next tab", "go back", "go forward", "refresh"]),
    ("Windows", ["switch window", "show desktop", "task view", "start menu", "maximize", "minimize",
                 "close window", "take screenshot"]),
    ("Media", ["louder", "quieter", "mute", "play music", "pause music", "next song"]),
]


def _beep(freq, ms):
    try:
        import winsound
        winsound.Beep(freq, ms)
    except Exception:                                           # noqa: BLE001
        pass


def main():
    print("QUANTIX VOICE - control your laptop by speaking")
    print("=" * 64)
    for name, phrases in GROUPS:
        print(f"{name:8s} " + ", ".join(p for p in phrases if p in PHRASES))
    print("=" * 64)
    print("HOLD  RIGHT CTRL  (or RIGHT ALT, or F9)  while you speak, then let go.")
    print("No need to say QUANTIX.")
    print('You can add "please", "can you", "a bit"... e.g. "please scroll down a bit".')
    print("Ctrl+C here to stop.\n")
    pc = PCLink()
    if not pc.real:
        print("Note: not running on Windows - actions are only printed (dry run).")
    voice = VoiceControl(enabled=True)
    voice.ptt_only = config.VOICE_PTT_ONLY
    last_status = None
    held = False
    pending = []                     # commands wait until Right Ctrl is up (else Ctrl+key combos)
    released_at = None               # to say so when nothing was heard at all
    heard_since = False
    try:
        while True:
            now = time.perf_counter()
            if voice.status != last_status:
                print(f"[voice] {voice.status}")
                last_status = voice.status
                if voice.status.startswith("OFF ("):
                    print("Voice could not start. NO RECOGNIZER: add English speech in Settings > Time &\n"
                          "language > Speech.  NO MIC: check the microphone in Settings > Sound.")
            down = pc.talk_key_down()
            if down:
                voice.ptt_last = now
            if down and not held:
                print(f"  * {down} held - listening... speak now, then let go")
                _beep(880, 60)
                heard_since = False
            if held and not down:
                released_at = now
            held = down
            got = voice.poll(now)
            if got or voice.rejected:
                heard_since = True
            pending += got
            while pending and not down:
                cmd, heard = pending.pop(0)
                stamp = time.strftime("%H:%M:%S")
                if cmd == "voice:listen":
                    msg = "(push-to-talk is on: just hold Right Ctrl)"
                elif cmd == "voice:sleep":
                    msg = "ok"
                else:
                    msg = pc.execute(cmd)
                    if msg is None:
                        msg = "(QUANTIX-app command - start main.py for this one)"
                print(f"{stamp}  heard \"{heard}\"  ->  {msg}")
                _beep(1320, 70)
            for heard, conf in voice.rejected:
                try:
                    pct = f"{float(conf.replace(',', '.')) * 100:.0f}%"
                except ValueError:
                    pct = "?"
                print(f"          not sure: heard \"{heard}\" ({pct} sure) - try again, a bit slower")
                _beep(300, 120)
            voice.rejected.clear()
            if released_at is not None and not down and now - released_at > config.VOICE_PTT_GRACE + 0.8:
                if not heard_since:
                    print("          heard nothing. Speak right after the beep, close to the microphone.\n"
                          "          Check: Settings > System > Sound > Input - the bar should move when you talk.")
                released_at = None
            time.sleep(0.02)
    except KeyboardInterrupt:
        pass
    finally:
        voice.stop()
        print("QUANTIX VOICE stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
