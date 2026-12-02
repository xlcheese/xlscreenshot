"""Window capture on X11 from the window's own picture (X11's Composite
extension): real see-through corners, the whole window even where another
covers it, menus on top, the pointer added; and the fallback to a photo of
the screen with the corners cut a little deeper."""
import helpers  # noqa: F401  (paths, a temporary home folder, English)
import math, time
import cairo
from gi.repository import Gtk, Gdk
from Xlib import display as xdisplay
from Xlib.ext import composite
from xlscreenshot import x11_composite, window_look, capture
from xlscreenshot.window import ScreenshotWindow

fails = []
def check(n, c): print(("PASS " if c else "FAIL ") + n); c or fails.append(n)
def settle(t=0.4):
    end = time.time() + t
    while time.time() < end:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(0.01)
def px(pb, x, y):
    o = y * pb.get_rowstride() + x * pb.get_n_channels()
    p = pb.get_pixels()[o:o + pb.get_n_channels()]
    return tuple(p) if len(p) == 4 else tuple(p) + (255,)

R = 24   # the test window's corner radius
def rounded_window(x, y, w, h, rgb, popup=False, see_through=True):
    win = Gtk.Window(type=Gtk.WindowType.POPUP if popup else Gtk.WindowType.TOPLEVEL)
    win.set_decorated(False); win.set_app_paintable(True)
    if see_through:
        win.set_visual(win.get_screen().get_rgba_visual())
    win.set_default_size(w, h); win.move(x, y)
    def draw(_w, cr):
        cr.set_operator(cairo.Operator.SOURCE); cr.set_source_rgba(0, 0, 0, 0); cr.paint()
        cr.set_operator(cairo.Operator.OVER)
        window_look._top_rounded(cr, 0, 0, w, h, 0 if popup else R)
        cr.set_source_rgb(*rgb); cr.fill()
    win.connect("draw", draw); win.show_all()
    return win

# A light desktop behind everything, as in the report (the white speck)
bg = Gtk.Window(type=Gtk.WindowType.POPUP); bg.set_default_size(1280, 800); bg.move(0, 0)
bg.connect("draw", lambda w, cr: (cr.set_source_rgb(0.95, 0.95, 0.95), cr.paint())); bg.show_all()
settle(0.5)
RECT = (500, 300, 300, 200)      # covers the middle of the screen, where Xvfb's pointer is
a = rounded_window(*RECT, (0.8, 0.2, 0.2)); settle(0.6)
xid = a.get_window().get_xid()

# An ordinary opaque window: without a compositor it has no picture of its
# own (windows with see-through corners always do: X11 keeps theirs itself)
ORECT = (40, 40, 160, 120)
opaque = rounded_window(*ORECT, (0.3, 0.6, 0.3), see_through=False); settle(0.6)
oxid = opaque.get_window().get_xid()
check("no compositor: an opaque window has no picture of its own (fall back), quietly",
      x11_composite.window_picture(oxid, ORECT) is None)
check("…a window with see-through corners has one anyway", x11_composite.window_picture(xid, RECT) is not None)

# Turn on offscreen drawing, as a compositor does
dpy = xdisplay.Display()
dpy.screen().root.composite_redirect_subwindows(composite.RedirectAutomatic); dpy.sync()
settle(0.8)
cover = rounded_window(700, 350, 200, 100, (0.2, 0.2, 0.9)); settle(0.6)     # covers A's right part
menu = rounded_window(520, 420, 80, 50, (0.1, 0.7, 0.2), popup=True); settle(0.6)  # a "menu" over A

o = x11_composite.window_picture(oxid, ORECT)
check("with a compositor: the opaque window's picture too, marked not see-through", o is not None and o[1] is False)
got = x11_composite.window_picture(xid, RECT)
check("with a compositor: the window's own picture", got is not None)
pb, transparent = got
check("…its size, as framed", (pb.get_width(), pb.get_height()) == (300, 200))
check("…with real transparency", transparent and pb.get_has_alpha())
check(f"…its top corners see-through (nothing of the light desktop): {px(pb, 1, 1)}", px(pb, 1, 1)[3] == 0)
check(f"…just inside the curve, solid window color: {px(pb, R, 2)}", px(pb, R, 2)[:3] == (204, 51, 51) and px(pb, R, 2)[3] == 255)
check(f"…the part another window covers is still the window: {px(pb, 290, 100)}", px(pb, 290, 100)[:3] == (204, 51, 51))
near = lambda p, q: all(abs(a - b) <= 2 for a, b in zip(p, q))
check(f"…and the menu over it is on top, where it is: {px(pb, 60, 145)}", near(px(pb, 60, 145)[:3], (26, 179, 51)))
no_menu, _t = x11_composite.window_picture(xid, RECT, with_menus=False)
check("…(without menus: the window under it)", px(no_menu, 60, 145)[:3] == (204, 51, 51))

# A see-through window with the window manager's title bar (a terminal with
# a see-through background, on Cinnamon): the frame's corners aren't really
# see-through in its picture, so it's marked for corner cutting
FRECT = (900, 500, 200, 120)
framed = rounded_window(*FRECT, (0.5, 0.5, 0.5)); settle(0.6)
fxid = framed.get_window().get_xid()
import subprocess
subprocess.run(["xprop", "-id", hex(fxid), "-f", "_NET_FRAME_EXTENTS", "32c",
                "-set", "_NET_FRAME_EXTENTS", "1,1,30,1"], check=True)
fgot = x11_composite.window_picture(fxid, FRECT)
check("a see-through window with a title bar: its picture, marked for corner cutting",
      fgot is not None and fgot[1] is False)
framed.destroy(); settle(0.3)

# The whole Window capture: corners kept see-through, the pointer added
tool = ScreenshotWindow(); tool.include_shadow = False
results = []
tool.update_screenshot_buffer = lambda p: results.append(p)
tool.restore_window = lambda: results.append(None)
win_info = {"id": xid, "rect": RECT, "maximized": False, "csd": True, "framed": False}
tool.include_pointer = False; tool.perform_window_grab(hex(xid), win_info)
plain = results[-1]
check("Window capture: see-through corners, no cut needed", plain is not None and px(plain, 1, 1)[3] == 0
      and px(plain, R, 2)[:3] == (204, 51, 51))
tool.include_pointer = True; tool.perform_window_grab(hex(xid), win_info)
with_ptr = results[-1]
pointer = capture.get_pointer_image()
_s, left, top = pointer
check("…Include Pointer: the real pointer is painted on it",
      with_ptr is not None and plain.get_pixels() != with_ptr.get_pixels())
tool.include_shadow = True; tool.include_pointer = False; tool.perform_window_grab(hex(xid), win_info)
shadowed = results[-1]
m = shadowed.get_width() - 300
check(f"…with a shadow: bigger ({shadowed.get_width()}x{shadowed.get_height()}), window intact",
      m > 0 and px(shadowed, m // 2 + R, m // 2 + 2)[:3] == (204, 51, 51))

# The fallback: a photo of the screen, corners cut a little rounder than the theme
dpy.screen().root.composite_unredirect_subwindows(composite.RedirectAutomatic); dpy.sync(); settle(0.8)
from gi.repository import GdkPixbuf
white = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 300, 200); white.fill(0xffffffff)
deeper = window_look.finish_window(white, radius=R, transparent=False)
at_theme = window_look.finish_window(white, radius=R - window_look.CUT_DEEPER, transparent=False)
# (19, 0) is just inside a corner of radius R, but outside one of R + 1.5: the
# sliver where what's behind a window's smoothed corner would show
check(f"fallback: the corner is cut {window_look.CUT_DEEPER} px rounder than the theme "
      f"(alpha {px(deeper, 19, 0)[3]} vs {px(at_theme, 19, 0)[3]} at the theme's radius)",
      px(deeper, 19, 0)[3] < 128 < px(at_theme, 19, 0)[3])
same = window_look.finish_window(white, radius=R, transparent=True)
check("a see-through window picture isn't cut at all", px(same, 15, 2)[3] == 255 and px(same, 0, 0)[3] == 255)
print("FAILURES:", fails or "none")
