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
WAKE_WORDS = ["quantix", "quantics", "computer"]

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
$gb.Append($choices)
$eng.LoadGrammar((New-Object System.Speech.Recognition.Grammar($gb)))
[Console]::Out.WriteLine('READY|' + $eng.RecognizerInfo.Culture.Name); [Console]::Out.Flush()
while ($true) {
  try {
    $r = $eng.Recognize([TimeSpan]::FromSeconds(30))
    if ($r -ne $null) { [Console]::Out.WriteLine('CMD|' + $r.Text + '|' + $r.Confidence); [Console]::Out.Flush() }
  } catch { [Console]::Out.WriteLine('ERR|' + $_.Exception.Message); [Console]::Out.Flush(); Start-Sleep -Milliseconds 500 }
}
"""


def parse_line(line, min_conf=None, require_wake=None):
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
    words = text.split()
    woke = bool(words) and words[0] in WAKE_WORDS
    if woke:
        text = " ".join(words[1:])
    if require_wake and not woke:
        return None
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
        if enabled:
            self.start()

    # -------------------------------------------------------------- process
    def start(self):
        if not sys.platform.startswith("win"):
            self.status = "OFF (WINDOWS ONLY)"
            return False
        phrases = ",".join("'" + p.replace("'", "") + "'" for p in PHRASES)
        wake = ",".join("'" + w + "'" for w in WAKE_WORDS)
        script = (PS_SCRIPT.replace("__PHRASES__", phrases).replace("__WAKE__", wake)
                  .replace("__WAKE_MIN__", "1" if config.VOICE_REQUIRE_WAKE else "0"))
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
    def inject(self, text, conf=0.95):
        """Testing / keyboard: pretend a phrase was heard."""
        self.q.put(f"CMD|{WAKE_WORDS[0]} {text}|{conf}")

    def poll(self, now=None):
        """Returns a list of (command, heard_text)."""
        now = time.perf_counter() if now is None else now
        out = []
        while True:
            try:
                line = self.q.get_nowait()
            except queue.Empty:
                break
            r = parse_line(line)
            if r is None:
                continue
            cmd, heard, _ = r
            self.last_heard, self.last_heard_t = heard, now
            out.append((cmd, heard))
        return out
