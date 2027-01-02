"""While recording: a thin red line around the area being recorded, so you can keep what you're showing
inside it. It's drawn just outside the area, so it isn't in the video, and clicks go through it.

Made of four thin windows (a top, bottom, left and right edge), so the middle is left alone. With a
compositor they're see-through, with a soft shadow outside the line; without one, just the line.
Not shown when the area is a whole monitor or the whole desktop: there's nowhere outside it to draw (and
on another monitor it would only confuse)."""

import cairo
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk

LINE_PX = 1     # how thick the line is
GAP_PX = 1      # between the line and the recorded area
SHADOW_PX = 6   # a soft shadow outside the line, when the desktop can draw see-through windows
SHADOW_ALPHA = 0.3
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
        screen = Gdk.Screen.get_default()
        # With a compositor (Cinnamon has one): see-through edges, with our own shadow on the outside only.
        # (An ordinary window would get the window manager's shadow, on both sides, and the inner half
        # would be in the video.) Without one: just the line.
        visual = screen.get_rgba_visual() if screen.is_composited() else None
        shadow = SHADOW_PX if visual is not None else 0
        # Kept on the monitor the area is on, so none of it shows on the next monitor
        display = Gdk.Display.get_default()
        mon = display.get_monitor_at_point(int(x + w / 2), int(y + h / 2)).get_geometry()
        out = GAP_PX + LINE_PX              # from the area to the outside of the line
        thick = LINE_PX + shadow
        # (side, window x, y, width, height); the line is on the side nearest the area
        pieces = []
        if y - out >= mon.y:
            pieces.append(("top", x - out - shadow, y - out - shadow, w + 2 * (out + shadow), thick))
        if y + h + out <= mon.y + mon.height:
            pieces.append(("bottom", x - out - shadow, y + h + GAP_PX, w + 2 * (out + shadow), thick))
        if x - out >= mon.x:
            pieces.append(("left", x - out - shadow, y - out, thick, h + 2 * out))
        if x + w + out <= mon.x + mon.width:
            pieces.append(("right", x + w + GAP_PX, y - out, thick, h + 2 * out))
        color = _red()
        for side, px, py, pw, ph in pieces:
            # Clipped to the monitor (a shadow can run off its edge)
            x0, y0 = max(px, mon.x), max(py, mon.y)
            x1, y1 = min(px + pw, mon.x + mon.width), min(py + ph, mon.y + mon.height)
            if x1 - x0 < 1 or y1 - y0 < 1:
                continue
            edge = Gtk.Window(type=Gtk.WindowType.POPUP)
            if visual is not None:
                edge.set_visual(visual)
            edge.set_app_paintable(True)
            edge.set_accept_focus(False)
            edge.set_default_size(round(x1 - x0), round(y1 - y0))
            edge.move(round(x0), round(y0))
            edge.connect("draw", self._on_draw, color, side, shadow, (px - x0, py - y0, pw, ph))
            edge.realize()
            # Clicks go through to whatever is under it
            edge.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
            edge.show()
            self.edges.append(edge)

    @staticmethod
    def _on_draw(widget, cr, color, side, shadow, piece):
        ox, oy, pw, ph = piece            # the whole piece, in this (maybe clipped) window
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.translate(ox, oy)
        if shadow:
            # Darkest by the line, fading outward
            if side == "top":
                grad, area = cairo.LinearGradient(0, shadow, 0, 0), (0, 0, pw, shadow)
            elif side == "bottom":
                grad, area = cairo.LinearGradient(0, LINE_PX, 0, ph), (0, LINE_PX, pw, shadow)
            elif side == "left":
                grad, area = cairo.LinearGradient(shadow, 0, 0, 0), (0, 0, shadow, ph)
            else:
                grad, area = cairo.LinearGradient(LINE_PX, 0, pw, 0), (LINE_PX, 0, shadow, ph)
            grad.add_color_stop_rgba(0, 0, 0, 0, SHADOW_ALPHA)
            grad.add_color_stop_rgba(1, 0, 0, 0, 0)
            cr.set_source(grad)
            cr.rectangle(*area)
            cr.fill()
        # The line: along the side nearest the area, from corner to corner of the frame
        Gdk.cairo_set_source_rgba(cr, color)
        if side == "top":
            cr.rectangle(shadow, shadow, pw - 2 * shadow, LINE_PX)
        elif side == "bottom":
            cr.rectangle(shadow, 0, pw - 2 * shadow, LINE_PX)
        elif side == "left":
            cr.rectangle(shadow, 0, LINE_PX, ph)
        else:
            cr.rectangle(0, 0, LINE_PX, ph)
        cr.fill()
        return True

    def hide(self):
        for edge in self.edges:
            edge.destroy()
        self.edges = []

    def is_shown(self):
        return bool(self.edges)
