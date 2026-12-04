"""
QUANTIX ULTIMATE - Stage 10 NEXUS
voice.py - offline voice commands ("QUANTIX, shield").

Uses the speech recogniser that is built into Windows (System.Speech, run through
PowerShell), so there is nothing to download or install and nothing leaves the PC.
The recogniser only listens for the fixed phrases below, which makes it fast and
accurate. Say the wake word first ("QUANTIX ..." or "computer ...") unless
config.VOICE_REQUIRE_WAKE is False.

If speech is not available (no microphone, no English recogniser, not Windows),
QUANTIX keeps running and shows VOICE: OFF with the reason.
"""

import os
import queue
import subprocess
import sys
import tempfile
import threading
import time

import config

# spoken phrase -> command id (handled by App.command in main.py)
PHRASES = {
    "open draw": "open:draw", "open drawing": "open:draw", "open notes": "open:notes",
    "open keyboard": "open:keyboard", "open calculator": "open:calc",
    "open objects": "open:objects", "open system": "open:system", "open settings": "open:system",
    "close all": "close_all", "close windows": "close_all",
    "summon core": "summon", "core": "summon", "dismiss core": "dismiss", "dismiss": "dismiss",
    "shield": "shield", "shield up": "shield", "shields up": "shield", "shield down": "shield_off",
    "visor": "visor", "visor scan": "visor", "scan": "visor",
    "blast": "blast", "repulsor": "blast",
    "fire": "fire", "dragon fire": "fire", "flame": "fire", "dragon flame": "fire",
    "hologram": "hologram", "show hologram": "hologram", "hide hologram": "hologram_off",
    "environment": "env", "sci fi mode": "env",
    "gravity": "gravity", "gravity on": "gravity", "zero gravity": "zerog", "physics off": "physics_off",
    "swarm": "swarm", "galaxy": "galaxy", "smoke": "smoke", "particles off": "particles_off",
    "freeze": "freeze", "freeze time": "freeze", "time freeze": "freeze", "resume": "unfreeze",
    "mouse on": "pc_on", "mouse mode": "pc_on", "control pc": "pc_on", "take control": "pc_on",
    "mouse off": "pc_off", "release control": "pc_off",
    "click": "pc_click", "right click": "pc_right_click", "double click": "pc_double_click",
    "switch window": "pc_switch", "show desktop": "pc_desktop", "task view": "key:task_view",
    "scroll up": "pc_scroll_up", "scroll down": "pc_scroll_down",
    "copy": "key:copy", "paste": "key:paste", "undo": "key:undo", "enter": "key:enter",
    "escape": "key:escape", "new tab": "key:new_tab", "close tab": "key:close_tab",
    "zoom in": "key:zoom_in", "zoom out": "key:zoom_out", "maximize": "key:maximize",
    "minimize": "key:minimize", "close window": "key:close_window",
    "open chrome": "app:chrome", "open browser": "app:browser", "open edge": "app:edge",
    "open notepad": "app:notepad", "open files": "app:files", "open explorer": "app:explorer",
    "open paint": "app:paint", "open windows settings": "app:settings", "open obs": "app:obs",
    "open youtube": "app:youtube", "open windows calculator": "app:calculator",
    "volume up": "vol_up", "volume down": "vol_down", "mute": "vol_mute",
    "play": "media_play", "pause": "media_play", "next track": "media_next",
    "brightness up": "bright_up", "brightness down": "bright_down",
    "screenshot": "screenshot", "capture": "screenshot",
    "art mode": "mode:art", "clean mode": "mode:clean", "demo mode": "mode:demo", "normal mode": "mode:normal",
    "tutorial": "tutorial", "help": "tutorial", "reset": "reset", "fullscreen": "fullscreen",
}

# Stage 13: control the whole laptop by voice
PHRASES.update({
    # listening mode: no wake word needed for a while
    "listen": "voice:listen", "wake up": "voice:listen", "stop listening": "voice:sleep", "sleep": "voice:sleep",
    # typing with Windows voice typing (Win+H)
    "dictate": "key:dictate", "start typing": "key:dictate", "stop typing": "key:dictate",
    "voice typing": "key:dictate",
    # mouse by voice
    "mouse up": "mouse:mouse_up", "mouse down": "mouse:mouse_down", "mouse left": "mouse:mouse_left",
    "mouse right": "mouse:mouse_right", "mouse far up": "mouse:mouse_up_far",
    "mouse far down": "mouse:mouse_down_far", "mouse far left": "mouse:mouse_left_far",
    "mouse far right": "mouse:mouse_right_far", "mouse center": "mouse:center", "mouse centre": "mouse:center",
    # editing
    "cut": "key:cut", "redo": "key:redo", "select all": "key:select_all", "save": "key:save",
    "save file": "key:save", "find": "key:find", "space": "key:space", "tab": "key:tab",
    "backspace": "key:backspace", "delete": "key:delete", "press enter": "key:enter",
    # browser / pages
    "go back": "key:go_back", "back": "key:go_back", "go forward": "key:go_forward", "forward": "key:go_forward",
    "refresh": "key:refresh", "reload": "key:refresh", "next tab": "key:next_tab",
    "previous tab": "key:previous_tab", "reopen tab": "key:reopen_tab", "address bar": "key:address_bar",
    "history": "key:history", "page up": "key:page_up", "page down": "key:page_down",
    "go to top": "key:top", "go to bottom": "key:bottom",
    # windows
    "start menu": "key:start_menu", "open start": "key:start_menu", "snip": "key:snip",
    "take screenshot": "key:snip", "lock screen": "key:lock", "lock laptop": "key:lock",
    "previous track": "media_prev",
    # apps and sites
    "open google": "app:google", "open gmail": "app:gmail", "open github": "app:github",
    "open whatsapp": "app:whatsapp", "open spotify": "app:spotify", "open word": "app:word",
    "open excel": "app:excel", "open powerpoint": "app:powerpoint", "open vs code": "app:vs code",
    "open code": "app:vs code", "open terminal": "app:terminal", "open command prompt": "app:command prompt",
    "open camera": "app:camera", "open store": "app:store", "open photos": "app:photos",
    "open task manager": "app:task manager",
})
WAKE_WORDS = ["quantix", "quantics", "computer"]

# Stage 13.1: talk normally. Optional polite words around a command, and synonyms.
PREFIXES = ["please", "can you", "could you", "hey", "now", "ok", "okay"]
SUFFIXES = ["please", "now", "for me", "a bit", "a little", "thanks", "thank you"]
SYNONYMS = {
    # open X  ->  launch / start / run X, and "go to" for websites
    **{f"{verb} {app}": f"app:{app}" for verb in ("launch", "start", "run")
       for app in ("chrome", "google", "youtube", "gmail", "whatsapp", "spotify", "word", "excel",
                   "powerpoint", "notepad", "paint", "files", "explorer", "terminal", "camera", "obs")},
    **{f"go to {site}": f"app:{site}" for site in ("google", "youtube", "gmail", "github")},
    "chrome": "app:chrome", "youtube": "app:youtube",
    # scrolling / pages
    "go down": "pc_scroll_down", "move down": "pc_scroll_down", "scroll": "pc_scroll_down",
    "go up": "pc_scroll_up", "move up": "pc_scroll_up", "previous page": "key:go_back",
    "next page": "key:page_down",
    # clicking
    "click it": "pc_click", "click here": "pc_click", "select": "pc_click", "press": "pc_click",
    "open it": "pc_double_click",
    # tabs and windows
    "open new tab": "key:new_tab", "open a new tab": "key:new_tab", "close this tab": "key:close_tab",
    "switch tab": "key:next_tab", "close this": "key:close_window", "close it": "key:close_window",
    "go home": "pc_desktop", "home screen": "pc_desktop", "switch app": "pc_switch",
    "make it bigger": "key:maximize", "make it smaller": "key:minimize",
    # typing
    "type": "key:dictate", "write": "key:dictate", "type something": "key:dictate", "send": "key:enter",
    "erase": "key:backspace", "remove": "key:backspace",
    # media
    "louder": "vol_up", "turn it up": "vol_up", "quieter": "vol_down", "softer": "vol_down",
    "turn it down": "vol_down", "stop music": "media_play", "pause music": "media_play",
    "play music": "media_play", "next song": "media_next", "previous song": "media_prev", "unmute": "vol_mute",
}
for _k, _v in SYNONYMS.items():
    PHRASES.setdefault(_k, _v)

PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try { Add-Type -AssemblyName System.Speech } catch { [Console]::Out.WriteLine('ERR|NO_SPEECH'); exit 1 }
$eng = $null
foreach ($c in @('en-US','en-GB','en-IN','en-AU')) {
  try { $eng = New-Object System.Speech.Recognition.SpeechRecognitionEngine([System.Globalization.CultureInfo]$c); break } catch {}
}
if ($eng -eq $null) { try { $eng = New-Object System.Speech.Recognition.SpeechRecognitionEngine } catch {} }
if ($eng -eq $null) { [Console]::Out.WriteLine('ERR|NO_RECOGNIZER'); exit 1 }
try { $eng.SetInputToDefaultAudioDevice() } catch { [Console]::Out.WriteLine('ERR|NO_MIC'); exit 1 }
$choices = New-Object System.Speech.Recognition.Choices
foreach ($p in @(__PHRASES__)) { $choices.Add($p) }
$gb = New-Object System.Speech.Recognition.GrammarBuilder
$gb.Culture = $eng.RecognizerInfo.Culture
$wake = New-Object System.Speech.Recognition.Choices
foreach ($w in @(__WAKE__)) { $wake.Add($w) }
$gb.Append((New-Object System.Speech.Recognition.GrammarBuilder($wake)), __WAKE_MIN__, 1)
$pre = New-Object System.Speech.Recognition.Choices
foreach ($w in @(__PREFIXES__)) { $pre.Add($w) }
$suf = New-Object System.Speech.Recognition.Choices
foreach ($w in @(__SUFFIXES__)) { $suf.Add($w) }
$gb.Append((New-Object System.Speech.Recognition.GrammarBuilder($pre)), 0, 1)
$gb.Append($choices)
$gb.Append((New-Object System.Speech.Recognition.GrammarBuilder($suf)), 0, 1)
$eng.LoadGrammar((New-Object System.Speech.Recognition.Grammar($gb)))
[Console]::Out.WriteLine('READY|' + $eng.RecognizerInfo.Culture.Name); [Console]::Out.Flush()
while ($true) {
  try {
    $r = $eng.Recognize([TimeSpan]::FromSeconds(30))
    if ($r -ne $null) { [Console]::Out.WriteLine('CMD|' + $r.Text + '|' + $r.Confidence); [Console]::Out.Flush() }
  } catch { [Console]::Out.WriteLine('ERR|' + $_.Exception.Message); [Console]::Out.Flush(); Start-Sleep -Milliseconds 500 }
}
"""


def parse_line(line, min_conf=None, require_wake=None):  # noqa: C901
    """'CMD|quantix shield|0.83' -> ('shield', 'QUANTIX SHIELD', 0.83) or None."""
    min_conf = config.VOICE_MIN_CONFIDENCE if min_conf is None else min_conf
    require_wake = config.VOICE_REQUIRE_WAKE if require_wake is None else require_wake
    parts = line.strip().split("|")
    if len(parts) < 3 or parts[0] != "CMD":
        return None
    text = parts[1].strip().lower()
    try:
        conf = float(parts[2].replace(",", "."))
    except ValueError:
        return None
    if conf < min_conf:
        return None
    text = " " + text + " "
    woke = False
    for w in WAKE_WORDS:
        if text.startswith(" " + w + " "):
            text, woke = text[len(w) + 1:], True
            break
    if require_wake and not woke:
        return None
    for p in sorted(PREFIXES, key=len, reverse=True):          # "please open chrome"
        if text.startswith(" " + p + " "):
            text = text[len(p) + 1:]
            break
    for p in sorted(SUFFIXES, key=len, reverse=True):          # "scroll down a bit"
        if text.endswith(" " + p + " "):
            text = text[:-(len(p) + 1)]
            break
    text = text.strip()
    cmd = PHRASES.get(text)
    if cmd is None:
        return None
    return cmd, parts[1].strip().upper(), conf


class VoiceControl:
    def __init__(self, enabled=True):
        self.q = queue.Queue()
        self.proc = None
        self.status = "OFF"
        self.last_heard = ""
        self.last_heard_t = -10.0
        self.enabled = enabled
        self._script_path = None
        self.awake_until = 0.0          # Stage 13: "QUANTIX LISTEN" -> no wake word needed
        self.ptt_only = False           # Stage 13.1: True = only listen while the talk key is held
        self.ptt_last = -10.0           # last time the talk key was down
        self.rejected = []              # (heard, confidence) not acted on, for feedback
        if enabled:
            self.start()

    # -------------------------------------------------------------- process
    def start(self):
        if not sys.platform.startswith("win"):
            self.status = "OFF (WINDOWS ONLY)"
            return False
        phrases = ",".join("'" + p.replace("'", "") + "'" for p in PHRASES)
        wake = ",".join("'" + w + "'" for w in WAKE_WORDS)
        pre = ",".join("'" + w + "'" for w in PREFIXES)
        suf = ",".join("'" + w + "'" for w in SUFFIXES)
        script = (PS_SCRIPT.replace("__PHRASES__", phrases).replace("__WAKE__", wake)
                  .replace("__PREFIXES__", pre).replace("__SUFFIXES__", suf)
                  .replace("__WAKE_MIN__", "0"))          # wake word checked in Python (listening mode)
        try:
            fd, path = tempfile.mkstemp(prefix="quantix_voice_", suffix=".ps1")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(script)
            self._script_path = path
            self.proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=0x08000000)                      # CREATE_NO_WINDOW
        except Exception as exc:                               # noqa: BLE001
            self.status = "OFF (NO POWERSHELL)"
            print(f"[voice] could not start: {exc!r}")
            return False
        self.status = "STARTING"
        threading.Thread(target=self._reader, daemon=True).start()
        return True

    def _reader(self):
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            if line.startswith("READY"):
                self.status = "LISTENING"
                print(f"[voice] listening ({line.split('|')[-1]}). Say: QUANTIX SHIELD")
            elif line.startswith("ERR|"):
                reason = line[4:]
                if reason in ("NO_SPEECH", "NO_RECOGNIZER", "NO_MIC"):
                    self.status = "OFF (" + reason.replace("_", " ") + ")"
                    print(f"[voice] off: {reason}")
                else:
                    print(f"[voice] {reason}")
            elif line.startswith("CMD|"):
                self.q.put(line)
        if self.status in ("STARTING", "LISTENING"):
            self.status = "OFF (STOPPED)"

    def stop(self):
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:                                  # noqa: BLE001
                pass
            self.proc = None
        if self._script_path:
            try:
                os.remove(self._script_path)
            except OSError:
                pass
        if self.status in ("LISTENING", "STARTING"):
            self.status = "OFF"

    # -------------------------------------------------------------- main loop side
    def inject(self, text, conf=0.95, wake=True):
        """Testing / keyboard: pretend a phrase was heard."""
        self.q.put(f"CMD|{WAKE_WORDS[0] + ' ' if wake else ''}{text}|{conf}")

    @property
    def listening_mode(self):
        return time.perf_counter() < self.awake_until

    def poll(self, now=None):
        """Returns a list of (command, heard_text)."""
        now = time.perf_counter() if now is None else now
        out = []
        while True:
            try:
                line = self.q.get_nowait()
            except queue.Empty:
                break
            awake = now < self.awake_until
            ptt = now - self.ptt_last <= config.VOICE_PTT_GRACE
            if self.ptt_only and not ptt:
                continue                                   # key not held: ignore everything
            r = parse_line(line, require_wake=False if (awake or ptt) else None,
                           min_conf=config.VOICE_PTT_MIN_CONFIDENCE if ptt else None)
            if r is None:
                if ptt:
                    parts = line.split("|")
                    if len(parts) >= 3:
                        self.rejected.append((parts[1].strip().upper(), parts[2]))
                continue
            cmd, heard, _ = r
            if cmd == "voice:listen":
                self.awake_until = now + config.VOICE_AWAKE_SECONDS
            elif cmd == "voice:sleep":
                self.awake_until = 0.0
            elif awake:
                self.awake_until = now + config.VOICE_AWAKE_SECONDS   # each command keeps it awake
            self.last_heard, self.last_heard_t = heard, now
            out.append((cmd, heard))
        return out
