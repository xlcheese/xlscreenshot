from common import *
from xlshared.ui import add_icon_search_path
# The Screens button with different monitor layouts: its icon is drawn from
# the layout in the display settings. Positions and sizes are in pixels, as
# the display settings give them.
LAYOUTS = {
    "side-by-side": [(0, 0, 1920, 1080), (1920, 0, 1920, 1080)],
    "three":        [(0, 0, 1920, 1080), (1920, 0, 1920, 1080), (3840, 0, 1920, 1080)],
    "portrait":     [(0, 0, 1080, 1920), (1080, 480, 2560, 1440)],
    "sizes":        [(0, 0, 2560, 1440), (2560, 672, 1366, 768)],
    "laptop-below": [(0, 0, 2560, 1440), (320, 1440, 1920, 1080)],
    "four":         [(0, 0, 1920, 1080), (1920, 0, 1920, 1080), (0, 1080, 1920, 1080), (1920, 1080, 1920, 1080)],
}

class _Monitor:
    def __init__(self, r): self.r = r
    def get_geometry(self):
        g = Gdk.Rectangle(); g.x, g.y, g.width, g.height = self.r; return g
    def get_scale_factor(self): return 1
    def connect(self, *a): return 0
    def __hash__(self): return hash(self.r)
    def __eq__(self, o): return isinstance(o, _Monitor) and o.r == self.r
_MONITORS = [_Monitor(r) for r in LAYOUTS["side-by-side"]]
Gdk.Display.get_n_monitors = lambda self: len(_MONITORS)
Gdk.Display.get_monitor = lambda self, i: _MONITORS[i]
Gdk.Display.get_primary_monitor = lambda self: _MONITORS[0]
Gdk.Display.get_monitor_at_point = lambda self, x, y: _MONITORS[0]
Gdk.Display.get_monitor_at_window = lambda self, w: _MONITORS[0]

from xlscreenshot.window import ScreenshotWindow
start_wm(); add_icon_search_path()
win = ScreenshotWindow(); win.show_all(); settle(1)
subprocess.run(["xdotool", "mousemove", "2870", "1790"]); settle(0.3)   # the pointer off the buttons
PAD = 10 * SCALE                 # some of the window around the button
for name, rects in LAYOUTS.items():
    _MONITORS[:] = [_Monitor(r) for r in rects]
    win._update_monitors(); settle(0.6)
    x, y, w, h = widget_box(win.screens_btn, win)
    pb = grab(win).new_subpixbuf(x - PAD, y - PAD, w + 2 * PAD, h + 2 * PAD)
    pb.savev(f"{OUT}/layout-{name}-{SUFFIX}.png", "png", [], [])
    print(name, pb.get_width(), pb.get_height())
