"""Grabbing pixels from the screen: the whole desktop, a region, or a window."""

import subprocess

from gi.repository import Gdk
import cairo


def screen_scale():
    """Device pixels per GTK unit: 2 on a HiDPI desktop set to 200%, else 1.

    GTK positions (the pointer, our windows) are in units; screen grabs and
    X window sizes (xwininfo) are in device pixels.
    """
    return Gdk.get_default_root_window().get_scale_factor()


def grab_screen():
    """Return a pixbuf of the whole desktop (all monitors), or None."""
    root = Gdk.get_default_root_window()
    return Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())


def get_pointer_position():
    """Pointer position on the desktop in device pixels, or None."""
    try:
        seat = Gdk.Display.get_default().get_default_seat()
        _screen, x, y = seat.get_pointer().get_position()
        scale = screen_scale()
        return x * scale, y * scale
    except Exception:
        return None


def get_pointer_image():
    """The pointer as it really looks right now, from X11's XFixes extension:
    (cairo surface, left, top), its top-left corner in desktop pixels. The
    theme's own pointer, at its own size. None if X11 can't tell us."""
    try:
        from array import array
        from Xlib import display as xdisplay
    except ImportError:
        return None
    try:
        dpy = xdisplay.Display()
    except Exception:
        return None
    try:
        if not dpy.has_extension("XFIXES"):
            return None
        dpy.xfixes_query_version()
        reply = dpy.xfixes_get_cursor_image(dpy.screen().root)
        w, h = reply.width, reply.height
        if w < 1 or h < 1 or len(reply.cursor_image) < w * h:
            return None
        # Premultiplied ARGB, one 32-bit number per pixel: cairo's ARGB32 exactly
        pixels = array("I", (p & 0xFFFFFFFF for p in reply.cursor_image[:w * h]))
        data = bytearray(pixels.tobytes())
        borrowed = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, w, h, w * 4)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)   # a copy that owns its pixels
        cr = cairo.Context(surface)
        cr.set_source_surface(borrowed, 0, 0)
        cr.paint()
        surface.flush()
        return surface, reply.x - reply.xhot, reply.y - reply.yhot
    except Exception:
        return None
    finally:
        dpy.close()


def draw_pointer_image(pixbuf, origin_x, origin_y, pointer):
    """Paint the real pointer (from get_pointer_image) onto pixbuf, whose
    top-left corner is at origin_x, origin_y on the desktop."""
    surface, left, top = pointer
    x, y = left - origin_x, top - origin_y
    w, h = pixbuf.get_width(), pixbuf.get_height()
    if x >= w or y >= h or x + surface.get_width() <= 0 or y + surface.get_height() <= 0:
        return pixbuf
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(out)
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()
    cr.set_source_surface(surface, x, y)
    cr.paint()
    out.flush()
    result = Gdk.pixbuf_get_from_surface(out, 0, 0, w, h)
    return result or pixbuf


def draw_cursor_on_pixbuf(pixbuf, origin_x, origin_y, pointer_pos, scale=1):
    """Draw a stand-in arrow pointer onto pixbuf (when the real one can't be had).

    origin_x/origin_y are the desktop coordinates of the pixbuf's top-left
    corner, so the pointer lands in the right place on cropped captures.
    """
    if pointer_pos is None:
        return pixbuf

    w, h = pixbuf.get_width(), pixbuf.get_height()
    cx = pointer_pos[0] - origin_x
    cy = pointer_pos[1] - origin_y

    # Pointer is completely outside this image: nothing to draw
    if cx < -12 * scale or cy < -20 * scale or cx >= w or cy >= h:
        return pixbuf

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()

    # Standard left-pointing arrow, tip at (cx, cy), as big as the desktop's scale
    points = [(0, 0), (0, 17), (4, 13), (7, 20), (9, 19), (6, 12), (12, 12)]
    cr.translate(cx, cy)
    cr.scale(scale, scale)
    cr.move_to(points[0][0] + 0.5, points[0][1] + 0.5)
    for px, py in points[1:]:
        cr.line_to(px + 0.5, py + 0.5)
    cr.close_path()

    cr.set_source_rgba(0, 0, 0, 1)
    cr.set_line_width(1.5)
    cr.set_line_join(cairo.LineJoin.MITER)
    cr.stroke_preserve()
    cr.set_source_rgba(1, 1, 1, 1)
    cr.fill()

    surface.flush()
    result = Gdk.pixbuf_get_from_surface(surface, 0, 0, w, h)
    return result if result else pixbuf


def add_pointer(pixbuf, origin_x, origin_y):
    """The pointer, as it is now, painted onto a picture whose top-left
    corner is at origin_x, origin_y on the desktop (the real one if X11 can
    tell us, otherwise the stand-in arrow)."""
    pointer = get_pointer_image()
    if pointer is not None:
        return draw_pointer_image(pixbuf, origin_x, origin_y, pointer)
    return draw_cursor_on_pixbuf(pixbuf, origin_x, origin_y, get_pointer_position(), screen_scale())


def capture_region(x, y, w, h, include_pointer):
    """Grab the desktop and crop to (x, y, w, h), in device pixels.

    The rectangle is clipped to the desktop, so windows that hang off an
    edge are captured correctly. Returns a new pixbuf, or None on failure.
    """
    pointer_pos = get_pointer_position() if include_pointer else None
    pointer = get_pointer_image() if include_pointer else None

    full = grab_screen()
    if full is None:
        return None

    screen_w, screen_h = full.get_width(), full.get_height()
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(screen_w, x + w)
    y2 = min(screen_h, y + h)
    if x2 - x1 < 1 or y2 - y1 < 1:
        return None

    region = full.new_subpixbuf(x1, y1, x2 - x1, y2 - y1).copy()
    if pointer is not None:
        region = draw_pointer_image(region, x1, y1, pointer)
    elif include_pointer:
        region = draw_cursor_on_pixbuf(region, x1, y1, pointer_pos, screen_scale())
    return region


def xprop_cardinals(window_id, prop):
    """Read a 4-value CARDINAL property (left, right, top, bottom) via xprop."""
    try:
        out = subprocess.check_output(
            ["xprop", "-id", window_id, prop],
            stderr=subprocess.DEVNULL, text=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    if "=" not in out:
        return None  # e.g. "_NET_FRAME_EXTENTS:  not found."
    try:
        values = [int(v) for v in out.split("=", 1)[1].split(",")]
    except ValueError:
        return None
    return values if len(values) == 4 else None


def get_window_geometry(window_id):
    """Return (x, y, w, h) of a client window in desktop coordinates."""
    out = subprocess.check_output(
        ["xwininfo", "-id", window_id], stderr=subprocess.DEVNULL, text=True
    )
    geo = {}
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("Absolute upper-left X:"):
            geo["x"] = int(line.split()[-1])
        elif line.startswith("Absolute upper-left Y:"):
            geo["y"] = int(line.split()[-1])
        elif line.startswith("Width:"):
            geo["w"] = int(line.split()[-1])
        elif line.startswith("Height:"):
            geo["h"] = int(line.split()[-1])
    if len(geo) != 4:
        raise RuntimeError("Could not parse xwininfo output")
    return geo["x"], geo["y"], geo["w"], geo["h"]


def window_capture_rect(window_id):
    """The area to capture for a window, including its titlebar and borders.

    Raises FileNotFoundError if xwininfo is missing, or another exception if
    the window can't be measured.
    """
    x, y, w, h = get_window_geometry(window_id)

    # GTK apps that draw their own titlebar (client-side decorations)
    # include an invisible shadow area in their window size.
    # _GTK_FRAME_EXTENTS tells us how much of that to trim off.
    gtk_ext = xprop_cardinals(window_id, "_GTK_FRAME_EXTENTS")
    if gtk_ext:
        left, right, top, bottom = gtk_ext
        x += left
        y += top
        w -= left + right
        h -= top + bottom

    # Add the window manager's titlebar and borders around the client,
    # so every window type is captured with its titlebar.
    # (Zero for client-side-decorated apps, which already include theirs.)
    frame = xprop_cardinals(window_id, "_NET_FRAME_EXTENTS")
    if frame:
        left, right, top, bottom = frame
        x -= left
        y -= top
        w += left + right
        h += top + bottom

    return x, y, w, h
