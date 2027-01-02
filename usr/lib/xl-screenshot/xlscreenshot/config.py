"""Facts about the program, and where xl-Screenshot keeps its settings."""

import json
import os

from xlshared.i18n import _
from xlshared.settings import config_dir, folder_or_empty, save_json
import shutil

# ---- About the program (shown in the menu, window title and About) ----

APP_ID = "io.github.xlcheese.XlScreenshot"   # also the name of the .desktop and icon files
APP_NAME = "xl-Screenshot"
# The window's title in Video mode (the panel's window list shows it); a name, left as it is
RECORDER_NAME = "xl-Screen Recorder"
APP_COMMAND = "xl-screenshot"                 # the command that starts it
APP_VERSION = "1.0.1"
APP_FALLBACK_ICON = "applets-screenshooter"   # used until xl-Screenshot has its own icon
APP_WEBSITE = "https://github.com/xlcheese/xlscreenshot"
APP_AUTHORS = ["Wesley Hayslip"]
APP_COPYRIGHT = "Copyright © 2026 Wesley Hayslip"
APP_CREDIT = _("Developed with the help of Claude, an AI assistant by Anthropic")

# ---- Settings ----

CONFIG_DIR = config_dir("xl-screenshot")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

# Where versions before the rename kept their settings
OLD_CONFIG_PATH = os.path.join(config_dir("xlscreenshot"), "config.json")

# The longest delay: on Wayland, Esc can't cancel a countdown (apps can't
# listen for keys there), so a long one would mean a long wait. These go to 11.
MAX_DELAY_SEC = 11

DEFAULT_CONFIG = {
    "save_format": "png",
    "last_save_dir": "",
    "delay_sec": 0,
    "include_pointer": False,
    "show_tray": False,        # the screenshot tray icon (click: a Selection screenshot)
    "show_video_tray": False,  # the recorder's tray icon (click: record a Selection)
    "include_shadow": False,   # Window captures with the window's shadow (Cinnamon's service)
    "fast_selection": False,   # Selection captures as soon as you let go (no handles or buttons)
    "tray_offered": False,     # the one-time "keep it in the tray?" question was asked
    "capture_mode": "shot",    # "shot" takes pictures, "video" records
    "video_preset": "",        # one of recorder.PRESET_KEYS; "" for the best this computer has
    "last_video_dir": "",
    "record_sound": False,     # recordings have the computer's sound...
    "record_mic": False,       # ...and/or the microphone's (both: mixed)
    "record_frame": True,      # a thin red line around a Selection or Window being recorded
    "keep_unsaved": True,      # an unsaved screenshot or video is still there next time
}
CAPTURE_MODES = ("shot", "video")


def _move_old_config():
    """Copy settings from before the rename (~/.config/xlscreenshot) once.

    The old folder is left alone, so nothing is lost if something goes wrong.
    """
    if os.path.exists(CONFIG_PATH) or not os.path.isfile(OLD_CONFIG_PATH):
        return
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        shutil.copy2(OLD_CONFIG_PATH, CONFIG_PATH)
        print(f"Settings copied from {OLD_CONFIG_PATH}")
    except OSError as e:
        print(f"Could not copy old settings: {e}")


def load_config():
    _move_old_config()
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    # Settings saved before the tray question existed belong to someone who
    # already uses xl-Screenshot: only a first-time user is asked
    if "tray_offered" not in data:
        data["tray_offered"] = True
    for key, default in DEFAULT_CONFIG.items():
        value = data.get(key, default)
        # Ignore values of the wrong type (e.g. a hand-edited config). Exactly
        # the type: true and false would otherwise count as numbers
        if type(value) is type(default):
            cfg[key] = value
    # ...and values that aren't one of the choices
    cfg["delay_sec"] = max(0, min(cfg["delay_sec"], MAX_DELAY_SEC))
    if cfg["save_format"] not in ("png", "jpeg", "webp"):
        cfg["save_format"] = "png"
    cfg["last_save_dir"] = folder_or_empty(cfg["last_save_dir"])
    cfg["last_video_dir"] = folder_or_empty(cfg["last_video_dir"])
    if cfg["capture_mode"] not in CAPTURE_MODES:
        cfg["capture_mode"] = "shot"
    from .recorder import PRESET_KEYS
    if cfg["video_preset"] not in PRESET_KEYS:
        cfg["video_preset"] = ""
    return cfg


def save_config(cfg):
    try:
        save_json(CONFIG_PATH, cfg)
    except OSError as e:
        print(f"Could not save config: {e}")
