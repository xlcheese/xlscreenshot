"""A window's own picture on X11, from the compositor, instead of a photo of
the screen where it is.

With a compositor running (Cinnamon always has one), every window is drawn
into an offscreen picture of its own before it reaches the screen. X11's
Composite extension lets us fetch that picture, so a Window capture gets:

- the window's real transparent rounded corners, for any theme and radius,
  with nothing of what's behind it;
- the whole window even where another window covers it, or where it hangs
  off the edge of the screen.

Menus, drop-down lists and tooltips are separate little windows on X11, so
the ones that overlap the window are layered on top, as they look on screen.
The pointer isn't in these pictures (the caller adds the real one).

Everything here returns None when the picture can't be had (no compositor,
a full-screen window the compositor draws directly, a window that just
closed...), and the caller falls back to a photo of the screen.
"""

import cairo
from gi.repository import Gdk


def _toplevel(dpy, root, wid):
    """The window directly below the root that holds wid: the window
    manager's frame (with the title bar) around an app's window, or the
    window itself."""
    win = dpy.create_resource_object("window", wid)
    while True:
        tree = win.query_tree()
        if tree.parent is None or tree.parent.id == root.id or tree.parent.id == 0:
            return win
        win = tree.parent


def _has_title_bar(dpy, wid):
    """True when the window manager draws this window's title bar and
    borders. Its frame may have see-through support (a terminal with a
    see-through background gets one), but the frame's rounded corners are
    cut by the compositor as it draws, not in the picture, where they're
    black: those corners still need cutting."""
    try:
        atom = dpy.intern_atom("_NET_FRAME_EXTENTS")
        prop = dpy.create_resource_object("window", wid).get_full_property(atom, 0)
        return prop is not None and any(prop.value)
    except Exception:
        return False


def _picture(win, width, height, depth):
    """The window's offscreen picture as a cairo surface, or None."""
    pixmap = win.composite_name_window_pixmap()
    try:
        image = pixmap.get_image(0, 0, width, height, 2, 0xFFFFFFFF)   # 2 = ZPixmap
    finally:
        pixmap.free()
    data = bytearray(image.data)
    stride = len(data) // height if height else 0
    if stride < width * 4:
        return None                         # not 32 bits per pixel: not a layout we read
    # 32-bit windows carry real transparency (premultiplied, as cairo wants);
    # 24-bit ones are opaque
    fmt = cairo.FORMAT_ARGB32 if depth == 32 else cairo.FORMAT_RGB24
    borrowed = cairo.ImageSurface.create_for_data(data, fmt, width, height, stride)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surface)
    cr.set_source_surface(borrowed, 0, 0)
    cr.paint()
    surface.flush()
    return surface


def window_picture(window_id, rect, with_menus=True):
    """The window's own picture, cropped to rect (x, y, w, h in desktop
    pixels: its title bar and borders, as Window capture frames it).

    Returns (pixbuf, transparent): transparent is True when the window's
    corners really are see-through in its picture, so no corner cutting is
    needed. None if the picture can't be had."""
    try:
        from Xlib import X, display as xdisplay, error as xerror
    except ImportError:
        return None
    try:
        dpy = xdisplay.Display()
    except Exception:
        return None
    try:
        if not dpy.has_extension("Composite"):
            return None
        # Errors are expected here (a window that isn't drawn offscreen):
        # they mean "fall back", so don't print them
        dpy.set_error_handler(lambda *a: None)
        dpy.composite_query_version()
        root = dpy.screen().root
        top = _toplevel(dpy, root, window_id)
        geo = top.get_geometry()
        pos = root.translate_coords(top, 0, 0)
        surface = _picture(top, geo.width, geo.height, geo.depth)
        if surface is None:
            return None
        rx, ry, rw, rh = rect
        out = cairo.ImageSurface(cairo.FORMAT_ARGB32, rw, rh)
        cr = cairo.Context(out)
        cr.set_source_surface(surface, pos.x - rx, pos.y - ry)
        cr.paint()

        if with_menus:
            # Menus and tooltips: mapped override-redirect windows stacked
            # above this one that overlap it, in stacking order
            children = root.query_tree().children
            above = False
            for child in children:
                if child.id == top.id:
                    above = True
                    continue
                if not above:
                    continue
                try:
                    attrs = child.get_attributes()
                    if not attrs.override_redirect or attrs.map_state != X.IsViewable:
                        continue
                    g = child.get_geometry()
                    p = root.translate_coords(child, 0, 0)
                    if p.x >= rx + rw or p.y >= ry + rh or p.x + g.width <= rx or p.y + g.height <= ry:
                        continue
                    menu = _picture(child, g.width, g.height, g.depth)
                    if menu is not None:
                        cr.set_source_surface(menu, p.x - rx, p.y - ry)
                        cr.paint()
                except xerror.XError:
                    continue                # closed while we looked
        out.flush()
        pixbuf = Gdk.pixbuf_get_from_surface(out, 0, 0, rw, rh)
        if pixbuf is None:
            return None
        return pixbuf, geo.depth == 32 and not _has_title_bar(dpy, window_id)
    except Exception:
        # BadMatch: the window isn't drawn offscreen (no compositor, or a
        # full-screen window shown directly); or it closed. Fall back.
        return None
    finally:
        dpy.close()
