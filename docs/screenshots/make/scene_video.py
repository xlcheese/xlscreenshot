from common import *
import scenery
from xlshared.ui import add_icon_search_path
from xlscreenshot.window import ScreenshotWindow
start_wm(); add_icon_search_path()
SW, SH = 2880, 1800
wall, poi = scenery.draw(SW, SH)
# the "desktop": the picture full screen, behind everything
desk = Gtk.Window(); desk.set_type_hint(Gdk.WindowTypeHint.DESKTOP); desk.set_decorated(False); desk.move(0, 0); desk.set_default_size(SW // 2, SH // 2)
area = Gtk.DrawingArea(); desk.add(area)
def draw_wall(_w, cr):
    cr.scale(0.5, 0.5); cr.set_source_surface(wall, 0, 0); cr.paint()
area.connect("draw", draw_wall); desk.show_all(); settle(1)
# xl-Screenshot in Video mode, after recording the cabin and the mountain
win = ScreenshotWindow(); win.show_all(); settle(1)
win.video_toggle.set_active(True); settle(0.5)
subprocess.run(["xdotool", "mousemove", "2870", "1790"]); settle(0.3)
win.menu_frame.set_active(False)        # (nothing to see: the window's the subject here)
win._begin_capture(); settle(0.5)
win.start_recording((260, 320, 1300, 1080)); settle(2.0)
win.stop_recording()
end = time.time() + 30
while win.video_path is None and time.time() < end:
    settle(0.2)
win.move(700, 80); settle(1.5)
raw = grab(win); save(decorate(raw), "video")
print("video window", raw.get_width(), raw.get_height())
# ...and its menu: every part at once
win.menu_button.set_active(True); settle(1.2)
pop = win.buffet.popup
menu = grab(pop)
wx, wy = win.get_window().get_origin()[1:]
px, py = pop.get_window().get_origin()[1:]
m = 40 * SCALE
body = decorate(raw)
W = max(body.get_width(), (px - wx) * SCALE + menu.get_width() + 2 * m)
H = max(body.get_height(), (py - wy) * SCALE + menu.get_height() + 2 * m)
out = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
cr = cairo.Context(out)
cr.set_source_surface(body, 0, 0); cr.paint()
# the menu with its own soft shadow, where it opens under the menu button
shade = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
sc = cairo.Context(shade)
ox, oy = m + (px - wx) * SCALE, m + (py - wy) * SCALE
sc.rectangle(ox, oy + 3 * SCALE, menu.get_width(), menu.get_height())
sc.set_source_rgba(0, 0, 0, 0.35 if not DARK else 0.5); sc.fill()
cr.set_source_surface(blur_alpha(shade, 5 * SCALE), 0, 0); cr.paint()
Gdk.cairo_set_source_pixbuf(cr, menu, ox, oy); cr.paint()
save(out, "menu")
win.menu_button.set_active(False); settle(0.3)
win.clear_video(notice=False)
