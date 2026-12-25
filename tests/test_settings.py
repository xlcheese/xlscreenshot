"""Settings, for both apps: saved safely (a new file swapped in, so an
interrupted save can't leave half a file), kept in $XDG_CONFIG_HOME when
that's set, and values that aren't one of the choices are set aside."""
import helpers  # noqa: F401  (paths, a temporary home folder, English)
import json, os, subprocess, sys, tempfile
from xlscreenshot import config as shot
from xlannotate import config as ann
from xlshared import settings

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))

# ---- Saving: a new file swapped in, nothing left over ----
for name, mod in (("xl-Screenshot", shot), ("xl-Annotate", ann)):
    cfg = mod.load_config()
    mod.save_config(cfg)
    with open(mod.CONFIG_PATH) as f:
        saved = json.load(f)
    leftovers = [n for n in os.listdir(mod.CONFIG_DIR) if n.endswith(".tmp")]
    check(f"{name}: saves its settings, with no temporary file left", saved == cfg and not leftovers)

# A save that fails part-way leaves the old settings as they were
before = open(shot.CONFIG_PATH).read()
class Unsaveable:
    pass
broken = dict(shot.load_config(), save_format=Unsaveable())    # can't be written as JSON
try:
    settings.save_json(shot.CONFIG_PATH, broken)
    raised = False
except TypeError:
    raised = True
check("a save that fails part-way: the old settings untouched, no temporary file",
      raised and open(shot.CONFIG_PATH).read() == before
      and not [n for n in os.listdir(shot.CONFIG_DIR) if n.endswith(".tmp")])

# A folder that can't be written to: a message, no crash
ro = tempfile.mkdtemp()
os.chmod(ro, 0o500)
if os.access(ro, os.W_OK):
    print("(running as root: the read-only check is skipped)")
else:
    try:
        settings.save_json(os.path.join(ro, "config.json"), {})
        check("a read-only folder: OSError, which save_config reports", False)
    except OSError:
        check("a read-only folder: OSError, which save_config reports", True)

# ---- Values that aren't one of the choices ----
write(shot.CONFIG_PATH, {"delay_sec": True, "include_pointer": 1, "save_format": "bmp",
                         "last_save_dir": "/no/such/folder", "fast_selection": True})
cfg = shot.load_config()
check(f"xl-Screenshot: true isn't a delay, 1 isn't a yes, bmp isn't a format, a gone folder is forgotten {cfg['delay_sec'], cfg['include_pointer'], cfg['save_format'], cfg['last_save_dir']}",
      cfg["delay_sec"] == 0 and cfg["include_pointer"] is False and cfg["save_format"] == "png"
      and cfg["last_save_dir"] == "")
check("…while good values are kept", cfg["fast_selection"] is True)
write(shot.CONFIG_PATH, {"delay_sec": 99, "last_save_dir": helpers.PICTURES})
cfg = shot.load_config()
check("…a delay past the longest is cut to it, and a folder that's there is kept",
      cfg["delay_sec"] == shot.MAX_DELAY_SEC and cfg["last_save_dir"] == helpers.PICTURES)

write(ann.CONFIG_PATH, {"tool": "crop", "dash": "wavy", "font": "  ", "shadow": 1,
                        "last_open_dir": "/no/such/folder", "last_save_dir": helpers.PICTURES,
                        "sizes": {"line": True, "text": 9}, "tidy_shapes": False})
cfg = ann.load_config()
check(f"xl-Annotate: never starts in Crop, no wavy lines, no blank font, 1 isn't a yes {cfg['tool'], cfg['dash'], cfg['font'], cfg['shadow']}",
      cfg["tool"] == "arrow" and cfg["dash"] == "solid" and cfg["font"] == "Sans Bold" and cfg["shadow"] is False)
check("…a gone folder forgotten, one that's there kept",
      cfg["last_open_dir"] == "" and cfg["last_save_dir"] == helpers.PICTURES)
check(f"…true isn't a size, 9 is; good values kept {cfg['sizes']['line'], cfg['sizes']['text'], cfg['tidy_shapes']}",
      cfg["sizes"]["line"] == 6 and cfg["sizes"]["text"] == 9 and cfg["tidy_shapes"] is False)
write(ann.CONFIG_PATH, {"tool": "loupe", "dash": "dotted"})
cfg = ann.load_config()
check("…every real tool and line style is accepted", cfg["tool"] == "loupe" and cfg["dash"] == "dotted")

# The settings' list of tools and line styles matches the app's own
import gi
gi.require_version("Gtk", "3.0")
from xlannotate.canvas import TOOLS
from xlannotate.shapes import DASHES
check("…the tools and line styles it accepts are the app's own (all but Crop)",
      set(ann.TOOL_CHOICES) == set(TOOLS) - {"crop"} and set(ann.DASH_CHOICES) == set(DASHES))

# ---- $XDG_CONFIG_HOME and $XDG_DATA_HOME (read once per program, so in a fresh one) ----
xdg_config, xdg_data = tempfile.mkdtemp(), tempfile.mkdtemp()
code = """
import gi; gi.require_version("Gtk", "3.0")
from xlscreenshot import config as shot, tray
from xlannotate import config as ann
print(shot.CONFIG_DIR); print(shot.OLD_CONFIG_PATH); print(ann.CONFIG_DIR)
print(tray.AUTOSTART_DIR); print(tray._USER_HICOLOR)
"""
env = dict(os.environ, XDG_CONFIG_HOME=xdg_config, XDG_DATA_HOME=xdg_data, PYTHONPATH=helpers.LIB)
out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env).stdout.split("\n")
check(f"with XDG_CONFIG_HOME set: both apps' settings, and the login entry, go there {out[:4]}",
      out[:4] == [f"{xdg_config}/xl-screenshot", f"{xdg_config}/xlscreenshot/config.json",
                  f"{xdg_config}/xl-annotate", f"{xdg_config}/autostart"])
check(f"…and with XDG_DATA_HOME set, the tray icon's copy goes there {out[4:5]}",
      out[4:5] == [f"{xdg_data}/icons/hicolor"])
home = os.environ["HOME"]
check(f"without them, ~/.config as before {shot.CONFIG_DIR}",
      shot.CONFIG_DIR == f"{home}/.config/xl-screenshot" and ann.CONFIG_DIR == f"{home}/.config/xl-annotate")

print("FAILURES:", fails or "none")
raise SystemExit(1 if fails else 0)
