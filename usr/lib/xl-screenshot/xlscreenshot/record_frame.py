"""While recording: a thin red line around the area being recorded, so you can keep what you're showing
inside it. It's drawn just outside the area, so it isn't in the video, and clicks go through it.

Made of four thin windows (a top, bottom, left and right edge), so the middle is left alone. With a
compositor they're see-through, with a soft shadow outside the line, the one drawn for X11 Window
captures (window_look), with its middle cut out so none of it is in the video; without one, just the
line.
Not shown when the area is a whole monitor or the whole desktop: there's nowhere outside it to draw (and
on another monitor it would only confuse)."""

import cairo
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk

from .window_look import SHADOW_REACH, SHADOW_DROP

LINE_PX = 1     # how thick the line is
GAP_PX = 1      # between the line and the recorded area
FALLBACK_RED = "#fc4138"    # Mint-Y's error color, the same red as the recording light


def _rounded(cr, x, y, w, h, r):
    """A rectangle with corners rounded by r (none when r is 0)."""
    import math
    cr.new_path()
    if r <= 0:
        cr.rectangle(x, y, w, h)
        return
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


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
        x, y, w, h = (round(v / scale) for v in rect)
        screen = Gdk.Screen.get_default()
        # With a compositor (Cinnamon has one), see-through edges with our own shadow, outside only: as
        # ordinary windows, they'd get the window manager's shadow on both sides, and the inner half would
        # be in the video. Without one: just the line.
        visual = screen.get_rgba_visual() if screen.is_composited() else None
        out = GAP_PX + LINE_PX                      # from the area to the outside of the line
        reach = SHADOW_REACH if visual is not None else 0
        drop = SHADOW_DROP if visual is not None else 0
        # The whole frame, shadow and all: from here to here, on the screen
        fx0, fy0 = x - out - reach, y - out - reach + drop
        fx1, fy1 = x + w + out + reach, y + h + out + reach + drop
        picture = self._draw_frame(x - fx0, y - fy0, w, h, fx1 - fx0, fy1 - fy0, reach, drop)
        # Cut into four windows, leaving the area (and the gap round it) alone
        inner = (x - GAP_PX, y - GAP_PX, x + w + GAP_PX, y + h + GAP_PX)
        pieces = (
            (fx0, fy0, fx1, inner[1]),                      # top, corners and all
            (fx0, inner[3], fx1, fy1),                      # bottom
            (fx0, inner[1], inner[0], inner[3]),            # left
            (inner[2], inner[1], fx1, inner[3]),            # right
        )
        # Kept on the monitor the area is on, so none of it shows on the next monitor. A side whose line
        # doesn't fit on it is left out (the area is right at the edge)
        display = Gdk.Display.get_default()
        mon = display.get_monitor_at_point(x + w // 2, y + h // 2).get_geometry()
        fits = (y - out >= mon.y, y + h + out <= mon.y + mon.height,
                x - out >= mon.x, x + w + out <= mon.x + mon.width)
        for (px0, py0, px1, py1), side_fits in zip(pieces, fits):
            if not side_fits:
                continue
            px0, py0 = max(px0, mon.x), max(py0, mon.y)
            px1, py1 = min(px1, mon.x + mon.width), min(py1, mon.y + mon.height)
            if px1 - px0 < 1 or py1 - py0 < 1:
                continue
            edge = Gtk.Window(type=Gtk.WindowType.POPUP)
            if visual is not None:
                edge.set_visual(visual)
            edge.set_app_paintable(True)
            edge.set_accept_focus(False)
            edge.set_default_size(px1 - px0, py1 - py0)
            edge.move(px0, py0)
            edge.connect("draw", self._on_draw, picture, fx0 - px0, fy0 - py0)
            edge.realize()
            # Clicks go through to whatever is under it
            edge.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
            edge.show()
            self.edges.append(edge)

    @staticmethod
    def _draw_frame(ax, ay, w, h, width, height, reach, drop):
        """The frame as one picture, width x height, with the area at ax, ay, w x h (see-through)."""
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(surface)
        out = GAP_PX + LINE_PX
        if reach:
            # As window_look draws a window's shadow: many faint copies, each a little bigger, fading
            # like a blur, and dropped a little
            steps = 28
            for i in range(steps, 0, -1):
                t = i / steps
                spread = reach * t
                _rounded(cr, ax - out - spread, ay - out - spread + drop,
                         w + 2 * (out + spread), h + 2 * (out + spread), spread)
                cr.set_source_rgba(0, 0, 0, 0.034 * (1 - t) ** 2 + 0.005)
                cr.fill()
        # The line
        Gdk.cairo_set_source_rgba(cr, _red())
        cr.rectangle(ax - out, ay - out, w + 2 * out, h + 2 * out)
        cr.fill()
        # ...and nothing at all inside it
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.rectangle(ax - GAP_PX, ay - GAP_PX, w + 2 * GAP_PX, h + 2 * GAP_PX)
        cr.fill()
        surface.flush()
        return surface

    @staticmethod
    def _on_draw(widget, cr, picture, ox, oy):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(picture, ox, oy)
        cr.paint()
        return True

    def hide(self):
        for edge in self.edges:
            edge.destroy()
        self.edges = []

    def is_shown(self):
        return bool(self.edges)
