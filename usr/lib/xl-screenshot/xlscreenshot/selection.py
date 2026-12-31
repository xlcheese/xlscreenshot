"""The full-screen overlay for drawing a Selection rectangle."""

from gi.repository import Gtk, Gdk, GLib

from .capture import capture_region
from xlshared.i18n import _
# The look is shared with xl-Annotate's Crop. PANEL_PAD: how far the panel
# behind Cancel / Capture Selection reaches past the buttons
from xlshared.ui import (PANEL_PAD, SELECTION_HANDLE, theme_colors, rubberband_colors,
                         draw_panel, place_panel, draw_selection_box)


class SelectionOverlay(Gtk.Window):
    """The selection screen: a still picture of the desktop, dimmed, with the
    chosen area at normal brightness.

    It's an override-redirect window (GTK calls it a "popup"): the window
    manager leaves it alone. In Cinnamon that means it's drawn above the
    panels and appears and disappears instantly, with no window effects.
    Such windows don't get keyboard focus by themselves, so the overlay grabs
    the mouse and keyboard while it's up (that's what keeps Esc working)."""

    def __init__(self, parent_tool, still=None, monitor=None, group=None):
        """On X11: one overlay over every monitor, showing a picture grabbed
        here. On Wayland (still given): a picture Cinnamon took of the whole
        desktop, shown by one full-screen overlay per monitor (`monitor` is
        its index; `group` lists the overlays, which close together)."""
        self.still_mode = still is not None
        super().__init__(type=Gtk.WindowType.TOPLEVEL if self.still_mode else Gtk.WindowType.POPUP)
        self.parent_tool = parent_tool
        self.group = group if group is not None else [self]
        if self not in self.group:
            self.group.append(self)
        # Never shown on screen, but names the overlay in window lists
        self.set_title("xl-Screenshot Selection")
        self.captured = False
        # Fast Selection: no handles or buttons; letting go captures
        self.fast = bool(getattr(parent_tool, "fast_selection", False))

        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(True)
        self.set_can_focus(True)

        if self.still_mode:
            # Wayland: apps can't place windows, so one full-screen window per
            # monitor, each showing its part of the desktop picture
            display = Gdk.Display.get_default()
            geo = display.get_monitor(monitor).get_geometry()
            self.monitor_geo = (geo.x, geo.y, geo.width, geo.height)
            self.set_default_size(geo.width, geo.height)
            self.fullscreen_on_monitor(self.get_screen(), monitor)
        else:
            self.monitor_geo = None
            root = Gdk.get_default_root_window()
            screen_w = root.get_width()
            screen_h = root.get_height()
            # Cover the whole desktop (every monitor)
            self.set_default_size(screen_w, screen_h)
            self.resize(screen_w, screen_h)
            self.move(0, 0)
        self._grab_tries = 0
        self._grabbed = False
        # Where the overlay's top-left corner really is on the desktop
        # (normally 0, 0); drawing, button placement and the captured area
        # all allow for it, in case a window manager puts it elsewhere.
        self.origin_x = self.origin_y = 0
        if self.still_mode:
            self.origin_x, self.origin_y = self.monitor_geo[:2]

        self.start_x = -1
        self.start_y = -1
        self.rect_x = 0
        self.rect_y = 0
        self.rect_w = 0
        self.rect_h = 0

        self.is_dragging = False
        self.active_handle = None
        # Edges (x1, y1, x2, y2) of the rectangle when a handle drag started
        self.drag_edges = None
        self.handle_size = SELECTION_HANDLE
        self._current_cursor = Gdk.CursorType.CROSSHAIR

        # The theme's accent color (the outline), and the panel's colors
        self.theme_color, self.panel_color, self.panel_border = theme_colors(self)
        # Tinted like Cinnamon's own window picker and area selection
        self.mask_color, self.theme_color = rubberband_colors(self)

        if self.still_mode:
            self.bg_pixbuf = still
            # The picture is in real pixels; the desktop is in units
            desktop_w = max(g.x + g.width for g in (
                Gdk.Display.get_default().get_monitor(i).get_geometry()
                for i in range(Gdk.Display.get_default().get_n_monitors())))
            self.still_scale = still.get_width() / max(1, desktop_w)
        else:
            self.bg_pixbuf = Gdk.pixbuf_get_from_window(root, 0, 0, screen_w, screen_h)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                        Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK |
                        Gdk.EventMask.KEY_PRESS_MASK)

        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_button_press)
        self.connect("button-release-event", self.on_button_release)
        self.connect("motion-notify-event", self.on_motion_notify)
        self.connect("key-press-event", self.on_key_press)
        self.connect("destroy", self.on_destroy)
        self.connect("configure-event", self.on_configure)

        self.fixed = Gtk.Fixed()
        self.add(self.fixed)

        self.control_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        # The selection's size in real pixels, e.g. "640 × 480"
        self.size_label = Gtk.Label()
        self.size_label.get_style_context().add_class("dim-label")
        self.size_label.set_margin_start(4)
        self.size_label.set_margin_end(6)
        self.control_box.pack_start(self.size_label, False, False, 0)

        self.cancel_btn = Gtk.Button(label=_("Cancel"))
        self.cancel_btn.connect("clicked", self.on_cancel_clicked)
        self.control_box.pack_start(self.cancel_btn, False, False, 0)

        self.capture_btn = Gtk.Button(label=_("Capture Selection"))
        self.capture_btn.get_style_context().add_class("suggested-action")
        self.capture_btn.connect("clicked", self.on_capture_confirmed)
        self.control_box.pack_start(self.capture_btn, False, False, 0)

        self.fixed.put(self.control_box, 10, 10)
        if self.fast:
            # Only the size, shown while you drag
            self.cancel_btn.set_no_show_all(True)
            self.capture_btn.set_no_show_all(True)

        self.connect("map-event", lambda w, e: self._grab_input())
        self.connect("unmap-event", lambda w, e: self._release_input())

        self.show_all()
        self.control_box.hide()
        self.set_cursor(Gdk.CursorType.CROSSHAIR)
        self.present()

    def _grab_input(self):
        """Take the mouse and keyboard, so Esc and clicks reach us. Another
        program can briefly hold a grab (e.g. just after a click), so retry
        a few times. (On Wayland, our full-screen window simply has the
        focus: no grab.)"""
        if self.still_mode:
            return False
        seat = Gdk.Display.get_default().get_default_seat()
        status = seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True, None, None, None, None)
        self._grabbed = status == Gdk.GrabStatus.SUCCESS
        if not self._grabbed and self._grab_tries < 20:
            self._grab_tries += 1
            GLib.timeout_add(50, lambda: (self.get_mapped() and self._grab_input(), False)[1])
        return False

    def _release_input(self):
        if self._grabbed:
            Gdk.Display.get_default().get_default_seat().ungrab()
            self._grabbed = False
        return False

    def on_configure(self, widget, event):
        if self.still_mode:
            return False       # Wayland windows don't know where they are: the monitor says
        _ok, ox, oy = self.get_window().get_origin()
        if (ox, oy) != (self.origin_x, self.origin_y):
            self.origin_x, self.origin_y = ox, oy
            self.queue_draw()
        return False

    def set_cursor(self, cursor_type):
        display = Gdk.Display.get_default()
        cursor = Gdk.Cursor.new_for_display(display, cursor_type)
        self.get_window().set_cursor(cursor)

    def get_handles(self):
        if self.fast:
            return {}
        x, y, w, h = self.rect_x, self.rect_y, self.rect_w, self.rect_h
        s = self.handle_size
        return {
            "nw": (x - s, y - s, s*2, s*2),
            "ne": (x + w - s, y - s, s*2, s*2),
            "se": (x + w - s, y + h - s, s*2, s*2),
            "sw": (x - s, y + h - s, s*2, s*2),
            "n":  (x + w//2 - s, y - s, s*2, s*2),
            "s":  (x + w//2 - s, y + h - s, s*2, s*2),
            "w":  (x - s, y + h//2 - s, s*2, s*2),
            "e":  (x + w - s, y + h//2 - s, s*2, s*2),
        }

    def _handle_at(self, cx, cy):
        for h_type, (hx, hy, hw, hh) in self.get_handles().items():
            if hx <= cx <= hx + hw and hy <= cy <= hy + hh:
                return h_type
        return None

    def _paint_screen(self, cr, rect=None):
        """Paint the still picture of the desktop (or just rect of it). On a
        HiDPI desktop it has more pixels than we have units: draw it at 1/scale."""
        scale = self.still_scale if self.still_mode else self.get_scale_factor()
        cr.save()
        if rect:
            cr.rectangle(*rect)
            cr.clip()
        cr.scale(1 / scale, 1 / scale)
        Gdk.cairo_set_source_pixbuf(cr, self.bg_pixbuf, -self.origin_x * scale, -self.origin_y * scale)
        cr.paint()
        cr.restore()

    def on_draw(self, widget, cr):
        # Dimmed screenshot everywhere...
        self._paint_screen(cr)
        cr.set_source_rgba(*self.mask_color)
        cr.paint()

        if self.rect_w > 0 and self.rect_h > 0:
            # ...except inside the selection, which shows it undimmed
            self._paint_screen(cr, (self.rect_x, self.rect_y, self.rect_w, self.rect_h))

            centres = [(hx + hw / 2, hy + hh / 2) for hx, hy, hw, hh in self.get_handles().values()]
            draw_selection_box(cr, self.rect_x, self.rect_y, self.rect_w, self.rect_h,
                               self.theme_color, centres)

        if self.control_box.get_visible():
            a = self.control_box.get_allocation()
            draw_panel(cr, a.x - PANEL_PAD, a.y - PANEL_PAD, a.width + 2 * PANEL_PAD,
                       a.height + 2 * PANEL_PAD, self.panel_color, self.panel_border)

    def position_control_box(self):
        scale = self.still_scale if self.still_mode else self.get_scale_factor()
        self.size_label.set_text(f"{round(self.rect_w * scale)} × {round(self.rect_h * scale)}")
        _min, natural = self.control_box.get_preferred_size()
        btn_w, btn_h = natural.width, natural.height

        if self.still_mode:
            pad = PANEL_PAD
            px, py = place_panel((self.rect_x, self.rect_y, self.rect_w, self.rect_h),
                                 btn_w + 2 * pad, btn_h + 2 * pad,
                                 (0, 0, self.monitor_geo[2], self.monitor_geo[3]))
            self.fixed.move(self.control_box, px + pad, py + pad)
            return
        # Keep the buttons on the monitor that holds the selection
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_point(
            self.origin_x + self.rect_x + self.rect_w // 2,
            self.origin_y + self.rect_y + self.rect_h // 2
        )
        if monitor:
            geo = monitor.get_geometry()
            mon_x, mon_y, mon_w, mon_h = geo.x, geo.y, geo.width, geo.height
        else:
            root = Gdk.get_default_root_window()
            mon_x, mon_y, mon_w, mon_h = 0, 0, root.get_width(), root.get_height()
        # Desktop coordinates -> overlay coordinates
        mon_x -= self.origin_x
        mon_y -= self.origin_y

        # Work with the whole panel (buttons plus the card around them): below
        # the selection, its right edge lined up with the selection's
        pad = PANEL_PAD
        px, py = place_panel((self.rect_x, self.rect_y, self.rect_w, self.rect_h),
                             btn_w + 2 * pad, btn_h + 2 * pad, (mon_x, mon_y, mon_w, mon_h))
        target_x, target_y = px + pad, py + pad

        self.fixed.move(self.control_box, target_x, target_y)

    def _pointer_over_control_box(self, cx, cy):
        if not self.control_box.get_visible():
            return False
        alloc = self.control_box.get_allocation()
        return (alloc.x <= cx <= alloc.x + alloc.width and
                alloc.y <= cy <= alloc.y + alloc.height)

    def _handle_cursor_at(self, cx, cy):
        return {
            "nw": Gdk.CursorType.TOP_LEFT_CORNER,
            "ne": Gdk.CursorType.TOP_RIGHT_CORNER,
            "se": Gdk.CursorType.BOTTOM_RIGHT_CORNER,
            "sw": Gdk.CursorType.BOTTOM_LEFT_CORNER,
            "n":  Gdk.CursorType.TOP_SIDE,
            "s":  Gdk.CursorType.BOTTOM_SIDE,
            "w":  Gdk.CursorType.LEFT_SIDE,
            "e":  Gdk.CursorType.RIGHT_SIDE,
        }.get(self._handle_at(cx, cy))

    def _set_cursor_if_changed(self, cursor_type):
        if cursor_type != self._current_cursor:
            self._current_cursor = cursor_type
            self.set_cursor(cursor_type)

    def _clear_others(self):
        """Drawing on one monitor clears a selection on the others."""
        for other in self.group:
            if other is not self and other.rect_w:
                other.rect_w = other.rect_h = 0
                other.control_box.hide()
                other.queue_draw()

    def _panel_overlay(self):
        """The overlay whose monitor shows the buttons: on Wayland, the one
        holding the selection's lower-right corner, where the buttons go
        (with one overlay per monitor, each can only show them on its own).
        On X11 there's just one overlay."""
        if not self.still_mode or len(self.group) < 2:
            return self
        cx = self.origin_x + self.rect_x + max(0, self.rect_w - 1)
        cy = self.origin_y + self.rect_y + max(0, self.rect_h - 1)
        for overlay in self.group:
            x, y, w, h = overlay.monitor_geo
            if x <= cx < x + w and y <= cy < y + h:
                return overlay
        # The corner is in a gap between monitors: the one with most of the selection
        def overlap(o):
            x, y, w, h = o.monitor_geo
            ox = min(x + w, cx + 1) - max(x, cx + 1 - self.rect_w)
            oy = min(y + h, cy + 1) - max(y, cy + 1 - self.rect_h)
            return max(0, ox) * max(0, oy)
        return max(self.group, key=overlap)

    def _show_panel(self):
        """Show the buttons (or, for Fast Selection, the size) by the
        selection, on the monitor that holds its lower-right corner."""
        owner = self._panel_overlay()
        for overlay in self.group:
            if overlay is not owner and overlay.control_box.get_visible():
                overlay.control_box.hide()
                overlay.queue_draw()        # the card behind them
        # Show before positioning: a hidden box measures as 0x0, which would
        # put the buttons off to the right of the selection
        owner.control_box.show_all()
        owner.position_control_box()
        owner.queue_draw()

    def _mirror_to_others(self):
        """Wayland: a selection dragged across a seam is shown on every
        monitor it reaches. The overlay where the drag started keeps the
        pointer, so it alone knows where the selection is; the others get a
        copy, in their own coordinates, and each draws its part."""
        for other in self.group:
            if other is not self:
                other.rect_x = self.rect_x + self.origin_x - other.origin_x
                other.rect_y = self.rect_y + self.origin_y - other.origin_y
                other.rect_w, other.rect_h = self.rect_w, self.rect_h
                other.queue_draw()

    def on_button_press(self, widget, event):
        # A handle resizes the selection the other monitors show too: they
        # keep it (and the buttons, which follow it). Anything else starts
        # a new selection, which clears the old one everywhere.
        if not (event.button == 1 and self.rect_w > 0 and self.rect_h > 0
                and self._handle_at(event.x, event.y)):
            self._clear_others()
        if event.button == 1:
            if self.rect_w > 0 and self.rect_h > 0:
                handle = self._handle_at(event.x, event.y)
                if handle:
                    self.active_handle = handle
                    self.drag_edges = (self.rect_x, self.rect_y,
                                       self.rect_x + self.rect_w,
                                       self.rect_y + self.rect_h)
                    self.is_dragging = True
                    return True

            self.start_x = int(event.x)
            self.start_y = int(event.y)
            self.rect_x, self.rect_y = self.start_x, self.start_y
            self.rect_w, self.rect_h = 0, 0
            self.active_handle = None
            self.drag_edges = None
            self.is_dragging = True
            self.control_box.hide()
            self._set_cursor_if_changed(Gdk.CursorType.CROSSHAIR)
        return True

    def on_motion_notify(self, widget, event):
        cx, cy = int(event.x), int(event.y)

        if self.is_dragging:
            if self.active_handle:
                # Always work from the edges as they were when the drag
                # started, so dragging past the opposite edge flips cleanly.
                x1, y1, x2, y2 = self.drag_edges
                if "n" in self.active_handle: y1 = cy
                if "s" in self.active_handle: y2 = cy
                if "w" in self.active_handle: x1 = cx
                if "e" in self.active_handle: x2 = cx
                self.rect_x, self.rect_y = min(x1, x2), min(y1, y2)
                self.rect_w, self.rect_h = abs(x2 - x1), abs(y2 - y1)
            else:
                self.rect_x = min(self.start_x, cx)
                self.rect_y = min(self.start_y, cy)
                self.rect_w = abs(cx - self.start_x)
                self.rect_h = abs(cy - self.start_y)

            self.queue_draw()
            self._mirror_to_others()
            # The buttons (moving a handle) or Fast's size follow the
            # selection's corner as it moves, onto the other monitor too
            if (self.fast and self.rect_w > 5 and self.rect_h > 5) or \
                    any(o.control_box.get_visible() for o in self.group):
                self._show_panel()
            return True

        if self._pointer_over_control_box(cx, cy):
            self._set_cursor_if_changed(Gdk.CursorType.LEFT_PTR)
            return True

        if self.rect_w > 0 and self.rect_h > 0:
            handle_cursor = self._handle_cursor_at(cx, cy)
            if handle_cursor is not None:
                self._set_cursor_if_changed(handle_cursor)
                return True

        self._set_cursor_if_changed(Gdk.CursorType.CROSSHAIR)
        return True

    def on_button_release(self, widget, event):
        if event.button == 1:
            self.is_dragging = False
            self.active_handle = None
            self.drag_edges = None
            self._set_cursor_if_changed(Gdk.CursorType.CROSSHAIR)
            if self.fast:
                capture = self.rect_w > 5 and self.rect_h > 5
                for overlay in self.group:      # the size, on whichever monitor shows it
                    overlay.control_box.hide()
                    if not capture:
                        # Just a click, or a slip: nothing to capture, try again
                        overlay.rect_w = overlay.rect_h = 0
                        overlay.queue_draw()
                if capture:
                    self.on_capture_confirmed(None)
                return True
            if self.rect_w > 5 and self.rect_h > 5:
                self._show_panel()
        return True

    def on_key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.on_cancel_clicked(None)
            return True
        return False

    def on_destroy(self, widget):
        self._release_input()
        # The overlays on the other monitors close too (just one brings the window back)
        others = [o for o in self.group if o is not self]
        self.group.clear()
        for other in others:
            other.captured = True
            other.destroy()
        # Always bring the main window back, whether we captured or cancelled
        if self.parent_tool and not self.captured:
            self.parent_tool.restore_window()

    def on_cancel_clicked(self, button):
        self.destroy()

    def on_capture_confirmed(self, button):
        if self.still_mode and self.rect_w > 5 and self.rect_h > 5:
            return self._capture_from_still()
        if self.rect_w > 5 and self.rect_h > 5:
            self.hide()
            # The selection is in overlay units; capture in desktop pixels
            scale = self.get_scale_factor()
            rect = tuple(round(v * scale) for v in (self.rect_x + self.origin_x, self.rect_y + self.origin_y,
                                                    self.rect_w, self.rect_h))

            def do_capture():
                if self.parent_tool.record_rect is not None:
                    self.captured = True
                    self.destroy()
                    self.parent_tool.record_rect(rect)
                    return False
                pixbuf = capture_region(*rect, self.parent_tool.include_pointer)
                if pixbuf:
                    self.captured = True
                    self.parent_tool.update_screenshot_buffer(pixbuf)
                self.destroy()
                return False

            # Esc during the delay closes the overlay, which brings back the main window
            self.parent_tool.start_delay(do_capture, on_cancel=self.destroy)
        else:
            self.destroy()

    def _capture_from_still(self):
        """Wayland: cut the selection out of the picture we're showing, so you
        get exactly what you saw. With a delay, or with Include Pointer (the
        picture has no pointer), a fresh picture of that area is taken
        instead, once the overlay is gone (as on X11)."""
        x, y = self.rect_x + self.origin_x, self.rect_y + self.origin_y
        w, h = self.rect_w, self.rect_h
        tool = self.parent_tool
        for overlay in list(self.group):
            overlay.hide()
        # (and when Cinnamon is to copy the capture, as on the command line)
        if (tool.delay_sec > 0 or tool.include_pointer or getattr(tool.cinnamon, "copy_captures", False)) \
                and tool.cinnamon is not None:
            def done(pixbuf):
                self.captured = pixbuf is not None
                if pixbuf is not None:
                    tool.update_screenshot_buffer(pixbuf)
                self.destroy()
            tool.start_delay(lambda: tool.cinnamon.screenshot_area(
                round(x), round(y), round(w), round(h), tool.include_pointer, done), on_cancel=self.destroy)
            return
        k = self.still_scale
        px, py = max(0, round(x * k)), max(0, round(y * k))
        pw = min(round(w * k), self.bg_pixbuf.get_width() - px)
        ph = min(round(h * k), self.bg_pixbuf.get_height() - py)
        if pw > 0 and ph > 0:
            self.captured = True
            tool.update_screenshot_buffer(self.bg_pixbuf.new_subpixbuf(px, py, pw, ph).copy())
        self.destroy()


class WindowPickerOverlay(SelectionOverlay):
    """Window capture on X11 without Cinnamon's screenshot service: our
    look-alike of Cinnamon's window picker. The desktop is tinted like
    Selection, and the window under the pointer is lifted out of the tint;
    a click picks it; Esc, or a click on the desktop, cancels. windows: from x11_windows.list_windows(),
    top first, in desktop pixels. on_picked(window) is called with the
    window picked (the overlay is gone by then)."""

    def __init__(self, parent_tool, windows, on_picked):
        self.windows = windows
        self.on_picked = on_picked
        self.hovered = None
        super().__init__(parent_tool)
        self.set_title("xl-Screenshot Window")
        # Lift the window already under the pointer, before the mouse moves
        try:
            _screen, px, py = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
            self._hover(px - self.origin_x, py - self.origin_y)
        except Exception:
            pass

    def get_handles(self):
        return {}                  # a window is picked, not adjusted

    def position_control_box(self):
        pass                       # no panel: a click is the choice

    def _hover(self, x, y):
        """Lift the top window under overlay point (x, y)."""
        from .x11_windows import window_at
        scale = self.get_scale_factor()
        win = window_at(self.windows, (x + self.origin_x) * scale, (y + self.origin_y) * scale)
        if win is self.hovered:
            return
        self.hovered = win
        if win is None:
            self.rect_x = self.rect_y = self.rect_w = self.rect_h = 0
        else:
            wx, wy, ww, wh = win["rect"]
            self.rect_x, self.rect_y = wx / scale - self.origin_x, wy / scale - self.origin_y
            self.rect_w, self.rect_h = ww / scale, wh / scale
        self.queue_draw()

    def on_motion_notify(self, widget, event):
        self._hover(event.x, event.y)
        return True

    def on_button_press(self, widget, event):
        if event.button != 1:
            return True
        self._hover(event.x, event.y)
        picked = self.hovered
        if picked is None:
            self.destroy()         # a click on the desktop cancels, as in Cinnamon's picker
            return True
        self.captured = True       # don't bring the main window back: a capture follows
        self.destroy()
        self.on_picked(picked)
        return True

    def on_button_release(self, widget, event):
        return True
