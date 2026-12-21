"""Wayland's Selection with two monitors: one overlay per monitor, and a
selection dragged across the seam shows on both (each draws its part), while
the capture is still the whole area. The monitors are faked: the test screen
is one."""
import helpers  # noqa: F401  (paths, a temporary home folder, English)
import time
import xs_shim as xs
from gi.repository import Gtk, Gdk, GdkPixbuf

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

def settle(sec=0.2):
    t0 = time.time()
    while time.time() - t0 < sec:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(0.01)

class E: pass
def ev(x, y, b=1): e = E(); e.x, e.y, e.button = x, y, b; return e

# Two 640 x 800 monitors side by side
class FakeMonitor:
    def __init__(self, x): self.x = x
    def get_geometry(self):
        r = Gdk.Rectangle(); r.x, r.y, r.width, r.height = self.x, 0, 640, 800; return r
    def get_scale_factor(self): return 1
    def connect(self, *a): return 0
    def __hash__(self): return hash(self.x)
    def __eq__(self, o): return isinstance(o, FakeMonitor) and o.x == self.x
MONS = [FakeMonitor(0), FakeMonitor(640)]
Gdk.Display.get_n_monitors = lambda self: len(MONS)
Gdk.Display.get_monitor = lambda self, i: MONS[i]
Gdk.Display.get_monitor_at_point = lambda self, x, y: MONS[1] if x >= 640 else MONS[0]
Gdk.Display.get_primary_monitor = lambda self: MONS[0]
Gdk.Display.get_monitor_at_window = lambda self, win: MONS[0]

# Cinnamon's picture of the whole desktop: the left half red, the right half blue
still = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 1280, 800)
still.fill(0xCC2222FF)
still.new_subpixbuf(640, 0, 640, 800).fill(0x2222CCFF)

app = xs.XLScreenshotTool(); app.show_all(); settle(0.3)
app.delay_sec = 0; app.include_pointer = False; app.fast_selection = False
app.hide()
got = []
app.update_screenshot_buffer = lambda pb: got.append(pb)

def overlays():
    group = []
    for i in range(2):
        xs.SelectionOverlay(app, still=still, monitor=i, group=group)
    settle(0.4)
    return group

left, right = group = overlays()
check("an overlay per monitor, each knowing where its monitor is",
      (left.origin_x, right.origin_x) == (0, 640))

# Drag on the left monitor, from (500, 100) to (800, 300) on the desktop: the
# left overlay keeps the pointer, so the end is past its right edge (800 > 640)
left.on_button_press(left, ev(500, 100))
left.on_motion_notify(left, ev(800, 300))
check(f"the left monitor: the selection, to its edge and beyond {left.rect_x, left.rect_y, left.rect_w, left.rect_h}",
      (left.rect_x, left.rect_y, left.rect_w, left.rect_h) == (500, 100, 300, 200))
check(f"the right monitor shows its part too, in its own coordinates {right.rect_x, right.rect_y, right.rect_w, right.rect_h}",
      (right.rect_x, right.rect_y, right.rect_w, right.rect_h) == (-140, 100, 300, 200))

# What the right overlay draws: its part of the selection undimmed, the rest dimmed
def pixel(overlay, x, y):
    w, h = overlay.monitor_geo[2], overlay.monitor_geo[3]
    import cairo
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    cr = cairo.Context(surface)
    overlay.on_draw(overlay, cr)
    surface.flush()
    data = surface.get_data()
    o = y * surface.get_stride() + x * 4
    return data[o + 2], data[o + 1], data[o]
inside, outside = pixel(right, 100, 200), pixel(right, 300, 200)
check(f"…drawn there: undimmed inside the selection {inside}, dimmed outside {outside}",
      inside == (0x22, 0x22, 0xCC) and outside != inside)

left.on_button_release(left, ev(800, 300))
settle(0.2)
check("letting go: the buttons by the lower-right corner, on the right monitor",
      right.control_box.get_visible() and not left.control_box.get_visible())

# Moving the right-hand edge with its handle on the right monitor
hx, hy, hw, hh = right.get_handles()["e"]
right.on_button_press(right, ev(hx + hw // 2, hy + hh // 2))
right.on_motion_notify(right, ev(260, hy + hh // 2))      # desktop x 900
check(f"…a handle on the other monitor moves it, and both show it {left.rect_w, right.rect_w}",
      left.rect_w == right.rect_w == 400 and left.rect_x == 500 and right.rect_x == -140)
right.on_button_release(right, ev(260, hy + hh // 2))
settle(0.2)
check("…then the buttons are there", right.control_box.get_visible() and not left.control_box.get_visible())

# Capture: the whole area, across the seam
right.on_capture_confirmed(None)
settle(0.3)
pb = got[-1] if got else None
check(f"the capture is the whole area {pb and (pb.get_width(), pb.get_height())}",
      pb is not None and (pb.get_width(), pb.get_height()) == (400, 200))
if pb:
    px = lambda x: tuple(pb.get_pixels()[100 * pb.get_rowstride() + x * pb.get_n_channels():][:3])
    check(f"…red from the left monitor, blue from the right {px(10), px(390)}",
          px(10) == (0xCC, 0x22, 0x22) and px(390) == (0x22, 0x22, 0xCC))

# Moving a selection wholly onto the other monitor with the handles: the
# buttons follow it there (they used to stay behind, on the first monitor)
def buttons_on(overlay, other):
    if not overlay.control_box.get_visible() or other.control_box.get_visible():
        return False
    a = overlay.control_box.get_allocation()
    return 0 <= a.x and a.x + a.width <= overlay.monitor_geo[2]
def drag_handle(overlay, name, to_x):
    hx, hy, hw, hh = overlay.get_handles()[name]
    y = hy + hh // 2
    overlay.on_button_press(overlay, ev(hx + hw // 2, y))
    overlay.on_motion_notify(overlay, ev(to_x, y))
    overlay.on_button_release(overlay, ev(to_x, y))
    settle(0.2)

left, right = overlays()
left.on_button_press(left, ev(100, 100)); left.on_motion_notify(left, ev(300, 300))
left.on_button_release(left, ev(300, 300)); settle(0.2)
check("a selection on the left monitor: the buttons there", buttons_on(left, right))
drag_handle(left, "e", 1000)        # across the seam: the corner on the right
check("…its right edge dragged onto the right monitor: the buttons follow", buttons_on(right, left))
# Live, before letting go: the right edge (desktop 1000) back onto the left monitor
hx, hy, hw, hh = left.get_handles()["e"]
left.on_button_press(left, ev(hx + hw // 2, hy + hh // 2))
left.on_motion_notify(left, ev(500, hy + hh // 2)); settle(0.2)
check("…and back onto the left one as the corner crosses, while still dragging", buttons_on(left, right))
left.on_motion_notify(left, ev(hx + hw // 2, hy + hh // 2)); settle(0.2)
check("…and over again, still dragging", buttons_on(right, left))
left.on_button_release(left, ev(hx + hw // 2, hy + hh // 2)); settle(0.2)
drag_handle(left, "w", 800)         # all of it on the right now, dragged from the left
check(f"…its left edge dragged there too, from the left monitor: the buttons on the right {right.rect_x, right.rect_w}",
      (right.rect_x, right.rect_w) == (160, 200) and buttons_on(right, left))
check("…placed under the selection there", right.control_box.get_allocation().y > right.rect_y + right.rect_h)
# While a handle is being dragged, the buttons move with the corner (not only on letting go)
hx, hy, hw, hh = right.get_handles()["se"]
right.on_button_press(right, ev(hx + hw // 2, hy + hh // 2))
before = right.control_box.get_allocation().x
right.on_motion_notify(right, ev(hx + hw // 2 + 150, hy + hh // 2 + 50)); settle(0.2)
check(f"…while dragging a handle, the buttons move with the corner {before, right.control_box.get_allocation().x}",
      right.control_box.get_visible() and right.control_box.get_allocation().x == before + 150)
right.on_motion_notify(right, ev(hx + hw // 2, hy + hh // 2))
right.on_button_release(right, ev(hx + hw // 2, hy + hh // 2)); settle(0.2)
# And back (the screenshot in the report): from the right monitor, onto the left
drag_handle(right, "w", -600)       # desktop x 40
drag_handle(right, "e", -340)       # desktop x 300: all on the left
check(f"…dragged back onto the left monitor from the right: the buttons on the left {left.rect_x, left.rect_w}",
      (left.rect_x, left.rect_w) == (40, 260) and buttons_on(left, right))
left.destroy(); settle(0.3)

# Fast Selection across the seam: the size follows the corner while dragging
app.fast_selection = True
left, right = overlays()
left.on_button_press(left, ev(400, 100)); left.on_motion_notify(left, ev(600, 300))
check("Fast: the size by the corner, on the left monitor", left.control_box.get_visible() and not right.control_box.get_visible())
left.on_motion_notify(left, ev(900, 300))
check("…and on the right once the corner crosses the seam", right.control_box.get_visible() and not left.control_box.get_visible())
left.on_motion_notify(left, ev(402, 102))
left.on_button_release(left, ev(402, 102)); settle(0.2)
check("…a slip back to nothing: no size left on either, still open",
      not left.control_box.get_visible() and not right.control_box.get_visible() and left.get_visible())
left.on_button_press(left, ev(400, 100)); left.on_motion_notify(left, ev(900, 300))
n = len(got)
left.on_button_release(left, ev(900, 300)); settle(0.3)
check("…letting go after crossing: captured at once, the whole area",
      len(got) == n + 1 and (got[-1].get_width(), got[-1].get_height()) == (500, 200))
app.fast_selection = False

# A new drag on one monitor clears the old selection on both
left, right = overlays()
left.on_button_press(left, ev(500, 100)); left.on_motion_notify(left, ev(800, 300))
left.on_button_release(left, ev(800, 300))
right.on_button_press(right, ev(300, 500))
check("starting a new selection on the other monitor clears the old one", left.rect_w == 0)
right.on_motion_notify(right, ev(400, 600))
check("…and the new one shows only where it is", left.rect_x == 940 and right.rect_x == 300)
right.destroy(); settle(0.3)

# X11 (one overlay over every monitor): the buttons move with the corner while a handle is dragged
x11 = xs.SelectionOverlay(app); settle(0.4)
x11.on_button_press(x11, ev(100, 100)); x11.on_motion_notify(x11, ev(400, 300))   # on the left monitor
x11.on_button_release(x11, ev(400, 300)); settle(0.2)
hx, hy, hw, hh = x11.get_handles()["se"]
before = x11.control_box.get_allocation().x
x11.on_button_press(x11, ev(hx + hw // 2, hy + hh // 2))
x11.on_motion_notify(x11, ev(hx + hw // 2 + 150, hy + hh // 2 + 50)); settle(0.2)
check(f"X11: the buttons move with the corner while a handle is dragged {before, x11.control_box.get_allocation().x}",
      x11.control_box.get_visible() and abs(x11.control_box.get_allocation().x - before - 150) <= 2)
x11.destroy(); settle(0.3)

print("FAILURES:", fails if fails else "none")
raise SystemExit(1 if fails else 0)
