"""While recording: a thin red line around the area being recorded, so you can keep what you're showing
inside it. It's drawn just outside the area, so it isn't in the video, and clicks go through it.

Made of four thin windows (a top, bottom, left and right edge) rather than one see-through window, so it
works without a compositor too. Not shown when the area is a whole monitor or the whole desktop: there's
nowhere outside it to draw (and on another monitor it would only confuse)."""

import cairo
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk

LINE_PX = 2     # how thick the line is
GAP_PX = 1      # between the line and the recorded area
FALLBACK_RED = "#fc4138"    # Mint-Y's error color, the same red as the recording light


def _red():
    """The theme's error color (what the recording light is drawn in), or Mint-Y's red."""
    context = Gtk.StyleContext()
    found, color = context.lookup_color("error_color")
    if not found:
        color = Gdk.RGBA()
        color.parse(FALLBACK_RED)
    return color


class RecordingFrame:
    def __init__(self):
        self.edges = []

    @staticmethod
    def wanted(rect, scale=1):
        """Whether rect (real pixels) has room around it: not a whole monitor or the whole desktop."""
        x, y, w, h = (round(v / scale) for v in rect)
        screen = Gdk.Screen.get_default()
        if (x, y, w, h) == (0, 0, screen.get_width(), screen.get_height()):
            return False
        display = Gdk.Display.get_default()
        for i in range(display.get_n_monitors()):
            g = display.get_monitor(i).get_geometry()
            if (x, y, w, h) == (g.x, g.y, g.width, g.height):
                return False
        return True

    def show(self, rect, scale=1):
        """Around rect, in real pixels (as recorded); scale is the desktop's scale factor."""
        self.hide()
        if not self.wanted(rect, scale):
            return
        x, y, w, h = (v / scale for v in rect)
        # Kept on the monitor the area is on, so none of it shows on the next monitor
        display = Gdk.Display.get_default()
        mon = display.get_monitor_at_point(int(x + w / 2), int(y + h / 2)).get_geometry()
        out = GAP_PX + LINE_PX
        left, top = max(mon.x, x - out), max(mon.y, y - out)
        right, bottom = min(mon.x + mon.width, x + w + out), min(mon.y + mon.height, y + h + out)
        pieces = []
        if y - out >= mon.y:                                    # top
            pieces.append((left, y - out, right - left, LINE_PX))
        if y + h + out <= mon.y + mon.height:                   # bottom
            pieces.append((left, y + h + GAP_PX, right - left, LINE_PX))
        if x - out >= mon.x:                                    # left
            pieces.append((x - out, top, LINE_PX, bottom - top))
        if x + w + out <= mon.x + mon.width:                    # right
            pieces.append((x + w + GAP_PX, top, LINE_PX, bottom - top))
        color = _red()
        for px, py, pw, ph in pieces:
            if pw < 1 or ph < 1:
                continue
            edge = Gtk.Window(type=Gtk.WindowType.POPUP)
            edge.set_app_paintable(True)
            edge.set_accept_focus(False)
            edge.set_default_size(round(pw), round(ph))
            edge.move(round(px), round(py))
            edge.connect("draw", self._on_draw, color)
            edge.realize()
            # Clicks go through to whatever is under it
            edge.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
            edge.show()
            self.edges.append(edge)

    @staticmethod
    def _on_draw(widget, cr, color):
        Gdk.cairo_set_source_rgba(cr, color)
        cr.paint()
        return True

    def hide(self):
        for edge in self.edges:
            edge.destroy()
        self.edges = []

    def is_shown(self):
        return bool(self.edges)
