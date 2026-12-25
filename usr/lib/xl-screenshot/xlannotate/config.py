"""Facts about xl-Annotate, and where it keeps its settings."""

import json
import os

from xlshared.i18n import _
from xlshared.settings import config_dir, folder_or_empty, save_json

APP_ID = "io.github.xlcheese.XlAnnotate"     # also the name of the .desktop and icon files
APP_NAME = "xl-Annotate"
APP_COMMAND = "xl-annotate"
APP_VERSION = "1.0.0"
APP_FALLBACK_ICON = "applications-graphics"  # used until xl-Annotate has its own icon
APP_WEBSITE = "https://github.com/xlcheese/xlscreenshot"
APP_AUTHORS = ["Wesley Hayslip"]
APP_COPYRIGHT = "Copyright © 2026 Wesley Hayslip"
APP_CREDIT = _("Developed with the help of Claude, an AI assistant by Anthropic")

CONFIG_DIR = config_dir("xl-annotate")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_CONFIG = {
    "tool": "arrow",
    "stroke": [0.88, 0.11, 0.14, 1.0],   # line color (r, g, b, alpha), or None
    "fill": None,                        # fill color, or None
    "dash": "solid",
    "shadow": False,
    "font": "Sans Bold",
    "sizes": {"line": 6, "text": 6, "step": 6, "pixelate": 6, "loupe": 6},
    "tidy_shapes": True,                 # tidy rough freehand shapes into clean ones
    "last_open_dir": "",
    "last_save_dir": "",
}


# The choices some settings must be one of (canvas.TOOLS and shapes.DASHES
# hold them too; not imported here, so the settings load without GTK drawing)
TOOL_CHOICES = ("select", "arrow", "line", "freehand", "ink", "rectangle", "ellipse",
                "highlight", "text", "step", "pixelate", "loupe")
DASH_CHOICES = ("solid", "dashed", "dotted")


def _valid_color(value):
    return value is None or (isinstance(value, list) and len(value) == 4 and
                             all(type(v) in (int, float) and 0 <= v <= 1 for v in value))


def load_config():
    cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_CONFIG.items()}
    try:
        with open(CONFIG_PATH, "r") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if key in ("stroke", "fill"):
            if _valid_color(value):
                cfg[key] = value
        elif key == "sizes":
            if isinstance(value, dict):
                for group, size in value.items():
                    if group in cfg["sizes"] and type(size) in (int, float) and 1 <= size <= 20:
                        cfg["sizes"][group] = size
        elif type(value) is type(default):     # exactly: true isn't a number here
            cfg[key] = value
    # ...and values that aren't one of the choices (Crop is never a starting tool)
    if cfg["tool"] not in TOOL_CHOICES:
        cfg["tool"] = DEFAULT_CONFIG["tool"]
    if cfg["dash"] not in DASH_CHOICES:
        cfg["dash"] = DEFAULT_CONFIG["dash"]
    if not cfg["font"].strip():
        cfg["font"] = DEFAULT_CONFIG["font"]
    for key in ("last_open_dir", "last_save_dir"):
        cfg[key] = folder_or_empty(cfg[key])
    return cfg


def save_config(cfg):
    try:
        save_json(CONFIG_PATH, cfg)
    except OSError as e:
        print(f"Could not save config: {e}")
