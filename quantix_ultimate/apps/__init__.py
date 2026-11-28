"""QUANTIX Stage 8 window apps. Each module holds one app."""

from .objects_app import ObjectsApp
from .keyboard_app import KeyboardApp, TextBuffer
from .notes_app import NotesApp
from .draw_app import DrawApp
from .calc_app import CalcApp, safe_eval
from .system_app import SystemApp

ALL_APPS = [ObjectsApp, KeyboardApp, NotesApp, DrawApp, CalcApp, SystemApp]
