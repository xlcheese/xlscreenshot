import helpers  # paths, a temporary home folder, English
"""Resize, and Rotate & Flip (xlcheese/xlscreenshot#8)."""
import subprocess, time
subprocess.Popen(["openbox"], stderr=subprocess.DEVNULL); time.sleep(1)
from gi.repository import Gtk, Gdk, GdkPixbuf
import cairo
from xlshared.ui import add_icon_search_path
from xlannotate import shapes as S
from xlannotate.window import AnnotateWindow
add_icon_search_path()
fails = []
def check(n, c): print(("PASS " if c else "FAIL ") + n); c or fails.append(n)
def near(a, b, tol=1e-6): return all(abs(x - y) <= tol for x, y in zip(a, b))
def settle(t=0.3):
    end = time.time() + t
    while time.time() < end:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(0.01)
def pix(pb, x, y):
    o = int(y) * pb.get_rowstride() + int(x) * pb.get_n_channels(); return tuple(pb.get_pixels()[o:o + 3])
def picture(w=600, h=400):
    """White, with a red block in the top-left corner and a blue one bottom-right."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h); cr = cairo.Context(s)
    cr.set_source_rgb(1, 1, 1); cr.paint()
    cr.set_source_rgb(1, 0, 0); cr.rectangle(0, 0, 40, 30); cr.fill()
    cr.set_source_rgb(0, 0, 1); cr.rectangle(w - 40, h - 30, 40, 30); cr.fill()
    s.flush(); return Gdk.pixbuf_get_from_surface(s, 0, 0, w, h)
RED, BLUE = (255, 0, 0), (0, 0, 255)
def alpha(pb, x, y):
    return pb.get_pixels()[int(y) * pb.get_rowstride() + int(x) * pb.get_n_channels() + 3]

win = AnnotateWindow(); win.load_pixbuf(picture(), name="ops.png"); win.resize(900, 650); win.show_all(); settle(0.8)
cv = win.canvas
check("tool bar: Crop, Resize and Rotate & Flip together", win.image_tools.get_children() == [win.tool_buttons["crop"], win.resize_btn, win.rotate_btn])
arrow = S.ArrowShape(100, 100, 300, 100, stroke=(1, 0, 0, 1), size=6); arrow.set_middle(200, 40)
marks = [arrow, S.RectShape(50, 200, 100, 50, stroke=(0, 0, 1, 1), size=6), S.TextShape(400, 300, "Note", size=6),
         S.StepShape(500, 50, size=6), S.FreehandShape([(10, 10), (60, 80), (120, 40)], size=6),
         S.InkShape([(200, 300), (260, 330)], [1.0, 0.4], size=6), S.LoupeShape(300, 250, size=6),
         S.HighlightShape(20, 350, 80, 20), S.PixelateShape(450, 100, 80, 40, size=6)]
for m in marks: cv.add_shape(m.copy())
before = [m.copy() for m in cv.shapes]
def where(m):
    """Every number that says where a mark is."""
    if isinstance(m, S.LineShape): return (m.x1, m.y1, m.x2, m.y2) + tuple(m.middle())
    if isinstance(m, S.FreehandShape): return tuple(c for p in m.points for c in p)
    if isinstance(m, S.LoupeShape): return (m.cx, m.cy)
    if isinstance(m, S.StepShape): return (m.x, m.y)
    if isinstance(m, S.TextShape): b = m.bounds(); return (b[0] + b[2] / 2, b[1] + b[3] / 2)
    return (m.x, m.y, m.w, m.h)

# ---- rotate right ----
cv.transform_image("rotate-right")
b = cv.base
check("Rotate Right: 600x400 becomes 400x600", (b.get_width(), b.get_height()) == (400, 600))
check("…the top-left corner ends up top-right", pix(b, 399 - 5, 5) == RED and pix(b, 5, 599 - 5) == BLUE)
s0 = cv.shapes
check("…the step follows (500,50 -> 350,500)", near((s0[3].x, s0[3].y), (350, 500)))
check("…the box turns with it (50,200 100x50 -> 150,50 50x100)", near(where(s0[1]), (150, 50, 50, 100)))
check("…the curved arrow's ends and curve follow", near(where(s0[0]), (300, 100, 300, 300, 360, 200)))
check("…the text moves but stays upright", s0[2].text == "Note" and near(where(s0[2]), (400 - where(before[2])[1], where(before[2])[0]), 0.5))
check("…freehand and ink points follow; ink keeps its widths", near(where(s0[4])[:2], (390, 10)) and s0[5].widths == [1.0, 0.4])
check("…the loupe follows", near(where(s0[6]), (150, 300)))
for _ in range(3): cv.transform_image("rotate-right")
check("four turns: back to the start, pixels and every mark", (cv.base.get_width(), cv.base.get_height()) == (600, 400)
      and pix(cv.base, 5, 5) == RED and all(near(where(a), where(b), 1e-6) for a, b in zip(cv.shapes, before)))
cv.transform_image("rotate-left"); cv.transform_image("rotate-right")
check("Rotate Left undoes Rotate Right", all(near(where(a), where(b), 1e-6) for a, b in zip(cv.shapes, before)))

# ---- flips ----
cv.transform_image("flip-horizontal")
check("Flip Horizontally: left and right swap", pix(cv.base, 599 - 5, 5) == RED and pix(cv.base, 5, 399 - 5) == BLUE)
m0 = cv.shapes[0]
check("…the curved arrow is mirrored (still bowing up)", near(where(m0), (500, 100, 300, 100, 400, 40)))
cv.transform_image("flip-horizontal")
check("…twice is back to the start", all(near(where(a), where(b), 1e-6) for a, b in zip(cv.shapes, before)))
cv.transform_image("flip-vertical")
check("Flip Vertically: top and bottom swap", pix(cv.base, 5, 399 - 5) == RED and near(where(cv.shapes[3]), (500, 350)))
check("…the curve now bows down", cv.shapes[0].middle()[1] > 300)

# ---- undo / redo ----
undo = lambda: win.on_key_press(win, type("K", (), {"keyval": Gdk.KEY_z, "state": Gdk.ModifierType.CONTROL_MASK})())
redo = lambda: win.on_key_press(win, type("K", (), {"keyval": Gdk.KEY_z, "state": Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK})())
undo()
check("Undo puts the image and marks back", pix(cv.base, 5, 5) == RED and all(near(where(a), where(b), 1e-6) for a, b in zip(cv.shapes, before)))
redo()
check("Redo flips again", pix(cv.base, 5, 399 - 5) == RED)
undo()

# ---- resize ----
cv.resize_image(300, 200)
check("Resize to 300x200", (cv.base.get_width(), cv.base.get_height()) == (300, 200) and pix(cv.base, 3, 3) == RED)
check("…marks scale with it", near(where(cv.shapes[3]), (250, 25)) and near(where(cv.shapes[1]), (25, 100, 50, 25)))
check("…and so do line widths and sizes", abs(cv.shapes[0].size - 3) < 1e-6 and abs(cv.shapes[3].size - 3) < 1e-6)
undo()
check("Undo brings back the full size and the marks", cv.base.get_width() == 600 and all(near(where(a), where(b), 1e-6) for a, b in zip(cv.shapes, before)))
n = len(cv._undo)
check("resizing to the same size changes nothing", not cv.resize_image(600, 400) and len(cv._undo) == n)

# ---- the Resize sidebar ----
win.resize_btn.set_active(True); settle(0.4)
check("the Resize sidebar starts at the image's size", (win.resize_w.get_value_as_int(), win.resize_h.get_value_as_int(), win.resize_pct.get_value_as_int()) == (600, 400, 100))
win.resize_w.set_value(300); settle()
check("proportions locked: width 300 makes height 200 and 50%", (win.resize_h.get_value_as_int(), win.resize_pct.get_value_as_int()) == (200, 50))
win.resize_pct.set_value(200); settle()
check("200% makes 1200x800", (win.resize_w.get_value_as_int(), win.resize_h.get_value_as_int()) == (1200, 800))
win.resize_lock.set_active(False); win.resize_pct.set_value(100); win.resize_w.set_value(450); settle()
check("unlocked: the height stays put", (win.resize_w.get_value_as_int(), win.resize_h.get_value_as_int()) == (450, 400))
win.resize_apply.clicked(); settle(0.4)
check("Resize applies it and closes the sidebar", (cv.base.get_width(), cv.base.get_height()) == (450, 400) and not win.resize_panel.get_visible()
      and not win.resize_btn.get_active())
undo(); win.resize_lock.set_active(True)

# ---- Size: a bigger canvas around the picture, not scaled (xlcheese/xlscreenshot#13) ----
marks_before = [where(m) for m in cv.shapes]
check("a bigger canvas: 800x600 with the picture 100, 100 in", cv.resize_canvas(800, 600, 100, 100, (1, 1, 1, 1))
      and (cv.base.get_width(), cv.base.get_height()) == (800, 600))
check("…the picture isn't scaled, just moved", pix(cv.base, 103, 103) == RED and pix(cv.base, 50, 50) == (255, 255, 255))
check("…the marks move with it", near(where(cv.shapes[3]), tuple(v + 100 for v in marks_before[3])))
check("…and keep their sizes", abs(cv.shapes[0].size - 6) < 1e-6)
undo()
check("Undo brings back the size and the marks", cv.base.get_width() == 600
      and all(near(where(a), b, 1e-6) for a, b in zip(cv.shapes, marks_before)))
cv.resize_canvas(700, 500, 0, 0, (0, 0, 0, 0))
check("transparent fill: the new space is see-through, the picture isn't", cv.base.get_has_alpha()
      and alpha(cv.base, 650, 450) == 0 and alpha(cv.base, 3, 3) == 255 and pix(cv.base, 3, 3) == RED)
undo()
cv.resize_canvas(500, 300, -50, -50, (1, 1, 1, 1))
check("a smaller canvas trims the picture", (cv.base.get_width(), cv.base.get_height()) == (500, 300)
      and pix(cv.base, 0, 0) == (255, 255, 255) and pix(cv.base, 499, 299) == (255, 255, 255))
undo()

win.resize_btn.set_active(True); settle(0.4)
check("the sidebar has a Scale / Size switch, on Scale to start with", win.resize_scale_mode.get_active()
      and not win.resize_place[(0, 0)].get_parent().get_visible() and not win.resize_fill.get_visible())
check("it opens on the right, and the color panel makes way for it", win.resize_panel.get_visible()
      and not win.sidebar.get_visible() and win.resize_panel.translate_coordinates(win, 0, 0)[0] > cv.translate_coordinates(win, 0, 0)[0])
scale_w = win.resize_panel.get_allocated_width()
switch_x = win.resize_scale_mode.translate_coordinates(win.resize_panel, 0, 0)[0]
box_x = win.resize_w.translate_coordinates(win.resize_panel, 0, 0)[0]
win.resize_size_mode.set_active(True); settle()
check("switching to Size keeps the sidebar's width, so the switch doesn't move",
      win.resize_panel.get_allocated_width() == scale_w
      and win.resize_scale_mode.translate_coordinates(win.resize_panel, 0, 0)[0] == switch_x)
check("…nor the Width, Height and Scale boxes", win.resize_w.translate_coordinates(win.resize_panel, 0, 0)[0] == box_x)
check("Size shows Place (nine spots, Center chosen) and Fill, and keeps Width, Height and Scale",
      len(win.resize_place) == 9 and all(c.get_visible() for c in win.resize_place.values())
      and win.resize_place_chosen() == (1, 1) and win.resize_fill.get_visible()
      and win.resize_pct.get_visible() and win.resize_lock.get_visible())
check("Place is as wide as the boxes above it", abs(win.resize_place[(0, 0)].get_parent().get_allocated_width()
      - win.resize_w.get_allocated_width()) <= 1)
win.resize_pct.set_value(150); settle()
check("150%: a 900x600 canvas, with the picture in the middle",
      (win.resize_w.get_value_as_int(), win.resize_h.get_value_as_int()) == (900, 600) and win.resize_offsets() == (150, 100))
win.resize_place[(0, 0)].set_active(True); win.resize_pct.set_value(200); settle()
check("Top Left: the picture in the corner, whatever the size", win.resize_offsets() == (0, 0))
win.resize_place[(2, 1)].set_active(True); settle()
check("Right: the room is on the left", win.resize_offsets() == (600, 200))
win.resize_place[(1, 1)].set_active(True); settle()
win.resize_fill.set_active_id("black")
win.resize_apply.clicked(); settle(0.4)
check("Resize makes the canvas, in Size mode", (cv.base.get_width(), cv.base.get_height()) == (1200, 800)
      and pix(cv.base, 10, 10) == (0, 0, 0) and pix(cv.base, 303, 203) == RED)
check("…and the color panel is back", win.sidebar.get_visible() and not win.resize_panel.get_visible())
undo()
win.resize_btn.set_active(True); settle(0.4)
win.resize_place[(2, 2)].set_active(True); win.resize_w.set_value(300); settle()
check("a smaller canvas: Place says which part is kept (Bottom Right keeps that corner)", win.resize_offsets() == (-300, -200))
win.close_resize(); settle(0.3)
win.resize_btn.set_active(True); settle(0.4)
check("the sidebar remembers Size mode, and starts again from the picture's size, centered",
      win.resize_size_mode.get_active() and win.resize_w.get_value_as_int() == 600 and win.resize_place_chosen() == (1, 1))
win.close_resize(); settle()

key = lambda kv, shift=False: win.on_key_press(win, type("K", (), {"keyval": kv, "state": Gdk.ModifierType.SHIFT_MASK if shift else 0})())
# ---- Switching modes, and Reset ----
win.resize_btn.set_active(True); settle(0.4)
win.resize_scale_mode.set_active(True); win.resize_pct.set_value(60); settle(0.5)
win.resize_size_mode.set_active(True); settle(0.5)
check("Scale 60%, then Size: Size starts again from the picture's own size (no trimmed preview)",
      (win.resize_w.get_value_as_int(), win.resize_pct.get_value_as_int()) == (600, 100)
      and cv.base.get_width() == 600 and not cv.is_previewing())
win.resize_pct.set_value(150); win.resize_place[(0, 2)].set_active(True); settle(0.5)
win.resize_reset.clicked(); settle(0.5)
check("Reset: back to the picture's own size, in the middle, and the preview goes",
      (win.resize_w.get_value_as_int(), win.resize_h.get_value_as_int(), win.resize_pct.get_value_as_int()) == (600, 400, 100)
      and win.resize_place_chosen() == (1, 1) and cv.base.get_width() == 600 and not cv.is_previewing() and win.resize_panel.get_visible())
y_of = lambda w: w.translate_coordinates(win.resize_panel, 0, 0)[1]
x_of = lambda w: w.translate_coordinates(win.resize_panel, 0, 0)[0]
check("Reset, Cancel and Resize are at the bottom, Reset on the left",
      y_of(win.resize_apply) > y_of(win.resize_fill) and y_of(win.resize_reset) == y_of(win.resize_apply)
      and x_of(win.resize_reset) < x_of(win.resize_w) and x_of(win.resize_apply) > x_of(win.resize_w)
      and y_of(win.resize_apply) + win.resize_apply.get_allocated_height() > win.resize_panel.get_allocated_height() - 20)
check("Fill is as wide as the boxes", win.resize_fill.get_allocated_width() == win.resize_w.get_allocated_width())
# While it's open: only Resize (and zoom); the picture is a preview, so no drawing on it either
check("resizing: the tools, Crop, Rotate & Flip, menu and file buttons can't be clicked",
      not win.tool_buttons["crop"].is_sensitive() and not win.rotate_btn.is_sensitive()
      and not win.tool_buttons["arrow"].is_sensitive() and not win.menu_button.is_sensitive()
      and not any(b.is_sensitive() for b in win.file_buttons) and win.resize_btn.is_sensitive() and win.zoom_box.is_sensitive())
check("…and the picture takes no clicks", cv.locked)
key(Gdk.KEY_r); settle()
check("…R doesn't rotate", cv.base.get_width() == 600)
key(Gdk.KEY_Escape); settle(0.4)
check("Esc closes it, and everything's back", not win.resizing() and not cv.locked and win.rotate_btn.is_sensitive()
      and win.tool_buttons["arrow"].is_sensitive() and win.sidebar.get_visible() and win.menu_button.is_sensitive())

# ---- Fitted while it's open: the whole new canvas beside the sidebar, and the zoom label says so ----
cv.zoom_to(2.0); settle(0.5)
win.resize_btn.set_active(True); settle(0.4)
win.resize_size_mode.set_active(True); win.resize_pct.set_value(300); settle(0.8)
scale, ox, oy = cv._transform()
check("the new canvas fits beside the sidebar (every edge in sight)", cv.zoom is None
      and ox >= 0 and oy >= 0 and ox + cv.base.get_width() * scale <= cv.get_allocated_width() + 1
      and oy + cv.base.get_height() * scale <= cv.get_allocated_height() + 1)
check("…and the zoom label shows that scale", win.zoom_label_btn.get_label() == f"{round(scale * 100)}%" and scale < 1)
win.close_resize(); settle(0.5)
check("closing it brings back the zoom it had", cv.zoom == 2.0 and win.zoom_label_btn.get_label() == "200%")
cv.zoom_fit(); settle(0.3)

# ---- While cropping: only Crop (and zoom) can be used ----
win.tool_buttons["crop"].set_active(True); settle(0.4)
check("cropping: Resize, Rotate & Flip, the tools, colors, menu and file buttons can't be clicked",
      not win.resize_btn.is_sensitive() and not win.rotate_btn.is_sensitive()
      and not win.tool_buttons["arrow"].is_sensitive() and not win.sidebar.is_sensitive()
      and not win.menu_button.is_sensitive() and not any(b.is_sensitive() for b in win.file_buttons))
check("…but Crop itself and the zoom can", win.tool_buttons["crop"].is_sensitive() and win.zoom_box.is_sensitive()
      and win.crop_popover.get_visible())
key(Gdk.KEY_r); settle()
check("…and R doesn't rotate in the middle of a crop", cv.base.get_width() == 600)
key(Gdk.KEY_Escape); settle(0.4)
check("leaving Crop: everything's back", win.resize_btn.is_sensitive() and win.tool_buttons["arrow"].is_sensitive()
      and win.sidebar.is_sensitive() and win.menu_button.is_sensitive() and all(b.is_sensitive() for b in win.file_buttons))

# ---- Live preview while the sidebar is open ----
undos = len(cv._undo)
win.modified = False
win.resize_btn.set_active(True); settle(0.4)
win.resize_size_mode.set_active(True); win.resize_pct.set_value(150); settle(0.5)
check("Size: the new canvas shows on the image while the sidebar is open",
      (cv.base.get_width(), cv.base.get_height()) == (900, 600) and cv.is_previewing() and pix(cv.base, 153, 103) == RED)
check("…the marks move with it", near(where(cv.shapes[3]), tuple(v + o for v, o in zip(marks_before[3], (150, 100) * 2))))
check("…it isn't done yet: no Undo step, not marked as changed", len(cv._undo) == undos and not win.modified)
win.resize_fill.set_active_id("black"); settle(0.5)
check("…and follows the fill", pix(cv.base, 5, 5) == (0, 0, 0))
win.resize_place[(0, 0)].set_active(True); settle(0.5)
check("…and Place", pix(cv.base, 3, 3) == RED and pix(cv.base, 890, 590) == (0, 0, 0))
win.close_resize(); settle(0.3)
check("closing it without Resize puts the image back, marks and all", (cv.base.get_width(), cv.base.get_height()) == (600, 400)
      and not cv.is_previewing() and all(near(where(a), b, 1e-6) for a, b in zip(cv.shapes, marks_before)))
win.resize_btn.set_active(True); settle(0.4)
win.resize_scale_mode.set_active(True); win.resize_pct.set_value(50); settle(0.5)
check("Scale smaller: previewed", (cv.base.get_width(), cv.base.get_height()) == (300, 200) and cv.is_previewing())
win.resize_pct.set_value(80); settle(0.5)
check("…growing it again follows", cv.base.get_width() == 480)
win.resize_pct.set_value(200); settle(0.5)
check("…and bigger than it is: the image as it is (nothing to see)", cv.base.get_width() == 600 and not cv.is_previewing())
win.resize_pct.set_value(50); settle(0.5)
win.resize_apply.clicked(); settle(0.4)
check("Resize from a preview: done once, from the real image (one Undo step)",
      (cv.base.get_width(), cv.base.get_height()) == (300, 200) and not cv.is_previewing() and len(cv._undo) == undos + 1
      and near(where(cv.shapes[3]), tuple(v / 2 for v in marks_before[3])))
undo()
check("…and Undo brings it all back", cv.base.get_width() == 600 and all(near(where(a), b, 1e-6) for a, b in zip(cv.shapes, marks_before)))

# ---- the Rotate & Flip popover and keys ----
check("Rotate & Flip offers four choices with their keys", list(win.rotate_items) == ["rotate-left", "rotate-right", "flip-horizontal", "flip-vertical"])
win.rotate_btn.set_active(True); settle(0.3)
win.rotate_items["rotate-right"].clicked(); settle(0.3)
check("choosing Rotate Right rotates", cv.base.get_width() == 400 and not win.rotate_btn.get_popover().get_visible())
undo()
key(Gdk.KEY_r); check("R rotates right", cv.base.get_width() == 400 and pix(cv.base, 394, 5) == RED); undo()
key(Gdk.KEY_R, shift=True); check("Shift+R rotates left", cv.base.get_width() == 400 and pix(cv.base, 5, 594) == RED); undo()
key(Gdk.KEY_l); check("L flips horizontally", pix(cv.base, 594, 5) == RED); undo()
key(Gdk.KEY_L, shift=True); check("Shift+L flips vertically", pix(cv.base, 5, 394) == RED); undo()
key(Gdk.KEY_R); check("with Caps Lock (R without Shift) it still rotates right", pix(cv.base, 394, 5) == RED); undo()
print("FAILURES:", fails or "none")
