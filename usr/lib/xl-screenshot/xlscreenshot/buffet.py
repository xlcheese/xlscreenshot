# A copy of buffet.py from Buffet Menu, https://github.com/xlcheese/buffet-menu, as xl-Calculator has it
# (release 0.1.1, with the Buffet button's side, the packed rows from 0.1.4, and xl-Calculator's Wayland
# mode), by the same author and under the same license (GPL-3.0-or-later). Changes there are copied here.
# Left out here: the settings dialog (xl-Screenshot's menu has a set layout). Added here: tooltips on items
# (BuffetMenu.set_tooltips()), and check boxes and radio buttons that leave the menu open, for a menu of
# settings (BuffetMenu.set_toggles_stay_open(), BuffetMenu.set_active()).
"""Buffet menu: every menu of a GTK 3 application at once, in rows of columns, in a pop-up under its header bar.

The library that Buffet Menu (buffet_menu.py) uses: the buffet menu itself (BuffetMenu), with its settings and
their dialog (PreferencesDialog). buffet_menu_test.py is the test window it started as, with Xed's menus, and keeps
its own copy of this, for the Buffet Menu challenge (buffet_challenge.py), which is shared as those two files.
"""

import ctypes
import os

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from xlshared.i18n import _  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# A copy of icons/buffet-menu-symbolic.svg, used when the script is run on its own without the icons folder
ICON_SVG = """<?xml version="1.0" encoding="UTF-8"?>
<svg height="16px" viewBox="0 0 16 16" width="16px" xmlns="http://www.w3.org/2000/svg">
    <g fill="#2e3436">
        <!-- left column: heading, then three items -->
        <path d="m 0 2 h 7 v 2 h -7 z m 0 0"/>
        <path d="m 1 7 h 5 v 1 h -5 z m 0 0"/>
        <path d="m 1 10 h 5 v 1 h -5 z m 0 0"/>
        <path d="m 1 13 h 5 v 1 h -5 z m 0 0"/>
        <!-- right column: heading, then three items -->
        <path d="m 9 2 h 7 v 2 h -7 z m 0 0"/>
        <path d="m 10 7 h 5 v 1 h -5 z m 0 0"/>
        <path d="m 10 10 h 5 v 1 h -5 z m 0 0"/>
        <path d="m 10 13 h 5 v 1 h -5 z m 0 0"/>
    </g>
</svg>
"""

# Xed's menus, from xed/resources/ui/xed-ui.xml and xed/xed-ui.h, plus the items
# that Xed's standard plugins add (sort, time, joinlines, textsize, spell, docinfo).
# Each entry is one of:
#   ("item", label, accelerator)
#   ("check", label, accelerator, active)
#   ("file", name, accelerator, active)   a file name: no access key, and a radio item if active is not None
#   ("sub", label, [entries])
#   ("sep",)


# How the buffet menu puts its menus in rows. Rows are as wide as the window, or the screen (see WIDTH_WINDOW).
LAYOUT_EQUAL = "equal"     # one row, or else as few rows as fit, with as many menus in each: 7 menus are 4 + 3
LAYOUT_FILL = "fill"       # one row, or else as many menus in each row as fit: 7 menus may be 6 + 1
LAYOUT_TWO_ROWS = "two"    # two rows, with as many menus in each: more rows only if two don't fit
LAYOUT_FIXED = "fixed"     # a set number of menus per row
# Until a layout is chosen, the first time the menu opens picks LAYOUT_EQUAL for an application with up to this
# many menus, else LAYOUT_TWO_ROWS, and keeps it
STARTING_ONE_ROW_MENUS = 4
# What the buffet menu does when it doesn't fit below the header bar
NO_ROOM_MOVE = "move"      # keeps its rows as they are, and goes above the header bar, or over it
NO_ROOM_ROWS = "rows"      # stays below the header bar, with fewer, wider rows, as long as some fit there
# How the menus of a row line up
ROWS_LINED = "lined"       # each row of menus starts at the same height, with a line between the rows
ROWS_STACKED = "stacked"   # each menu right under the one above it: a shorter menu
ROWS_PACKED = "packed"     # stacked up, each menu under the shortest column (see packed_positions()): shorter still
# Packed: a menu only leaves the column plain stacking would put it in for one shorter by at least this many items,
# so that a menu that grows a little doesn't move the others about
PACKED_TOLERANCE_ITEMS = 2
# How wide the rows of the buffet menu can be
WIDTH_WINDOW = "window"    # as wide as the application's window
WIDTH_SCREEN = "screen"    # as wide as the screen
# How the buffet menu shows the keyboard shortcuts of its items
SHORTCUTS_SHOW = "show"         # next to each item, as in other menus
SHORTCUTS_TOOLTIP = "tooltip"   # in a tooltip when pointing at an item: narrower menus
SHORTCUTS_HIDE = "hide"         # not at all: the narrowest menus
# On Wayland: how far past the screen's corners the measuring pop-ups ask to open (see ScreenMeasure), and how
# long to wait for the window manager's answer
MEASURE_FAR = 30000
MEASURE_TIMEOUT_MS = 400
# A check box or radio button in a menu item: a 16 px indicator with 2 px before it and 6 px after it, as in Mint-Y
TOGGLE_SIZE, TOGGLE_BEFORE, TOGGLE_AFTER = 16, 2, 6
TOGGLE_WIDTH = TOGGLE_BEFORE + TOGGLE_SIZE + TOGGLE_AFTER

CSS = b"""
menu.buffet {
    margin: 0;
}
menu.buffet menuitem {
    padding-left: 14px;
    padding-right: 14px;
}
menu.buffet .buffet-heading {
    padding: 6px 14px 4px 14px;
    font-weight: bold;
}
"""

# Themes can set the colour of the menu titles with: @define-color buffet_heading_color #000000;
HEADING_COLOR = "buffet_heading_color"
# Room for the menu's own padding and borders, around its columns
MENU_FRAME = 16
# Room for the Buffet icon at the top of the menu, when it covers the header bar
COVER_BAR_ROOM = 48
# How the buffet menu is shown when it's open
MODE_FULL = "full"          # all the menus, in rows of columns
MODE_SCROLL = "scroll"      # all the menus, in a pop-up that scrolls
# The titles are 2 px larger than the menu items (1.5 pt at 96 dpi)
HEADING_GROWTH_PX = 2
# Taking the mouse and keyboard when the menu opens: tried this many times, this many milliseconds apart
GRAB_TRIES = 10
GRAB_RETRY_MS = 50
# The headings' style, as BuffetMenu.style_headings() last worked it out
heading_style = None
heading_css = None


def plain(label):
    """The label without its access key underscore. A double underscore stands for a real one."""
    return label.replace("__", "\0").replace("_", "").replace("\0", "_")


class MenuNode(Gtk.Box):
    __gtype_name__ = "BuffetMenuNode"


class ItemNode(Gtk.Box):
    __gtype_name__ = "BuffetItemNode"


class AcceleratorNode(Gtk.Label):
    __gtype_name__ = "BuffetAcceleratorNode"


class CheckNode(Gtk.DrawingArea):
    """The check box of a menu item, drawn by the theme."""
    __gtype_name__ = "BuffetCheckNode"
    render = staticmethod(Gtk.render_check)

    def __init__(self, active):
        super().__init__(width_request=TOGGLE_SIZE, height_request=TOGGLE_SIZE, valign=Gtk.Align.CENTER,
                         margin_start=TOGGLE_BEFORE, margin_end=TOGGLE_AFTER)
        self.set_active(active)

    def set_active(self, active):
        self.active = active
        if active:
            self.set_state_flags(Gtk.StateFlags.CHECKED, False)
        else:
            self.unset_state_flags(Gtk.StateFlags.CHECKED)

    def do_draw(self, cr):
        # As a menu item's own check box: the theme's background and border, then its icon (the tick, the dot, or
        # the whole box in themes that draw it as an image). render_check() and render_option() only draw the icon
        style = self.get_style_context()
        width, height = self.get_allocated_width(), self.get_allocated_height()
        Gtk.render_background(style, cr, 0, 0, width, height)
        Gtk.render_frame(style, cr, 0, 0, width, height)
        self.render(style, cr, 0, 0, width, height)
        return False


class RadioNode(CheckNode):
    """The radio button of a menu item, drawn by the theme."""
    __gtype_name__ = "BuffetRadioNode"
    render = staticmethod(Gtk.render_option)


MenuNode.set_css_name("menu")
ItemNode.set_css_name("menuitem")
AcceleratorNode.set_css_name("accelerator")
CheckNode.set_css_name("check")
RadioNode.set_css_name("radio")


class BuffetItem(Gtk.EventBox):
    """One item of the buffet menu, or of one of its submenus."""
    __gtype_name__ = "BuffetItem"

    def __init__(self, entry, path, column, toggle_space):
        super().__init__(visible_window=False)
        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK |
                        Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        kind, label = entry[0], entry[1]
        self.column = column
        self.entries = entry[2] if kind == "sub" else None
        self.accel = None if kind == "sub" else entry[2]
        self.path = path + [label if kind == "file" else plain(label)]
        self.enabled = True
        self.node = ItemNode(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(self.node)

        self.accel_node = None
        self.toggle = None
        if kind == "check":
            self.toggle = CheckNode(entry[3])
        elif kind == "file" and entry[3] is not None:
            self.toggle = RadioNode(entry[3])
        if self.toggle:
            self.node.pack_start(self.toggle, False, False, 0)
        elif toggle_space:
            self.node.pack_start(Gtk.Box(width_request=TOGGLE_WIDTH), False, False, 0)

        self.label = Gtk.Label(label=label, use_underline=kind != "file", xalign=0)
        self.node.pack_start(self.label, True, True, 0)
        if self.accel:
            accel_label = Gtk.accelerator_get_label(*Gtk.accelerator_parse(self.accel))
            self.accel_label = accel_label
            self.accel_node = AcceleratorNode(label=accel_label, margin_start=24, no_show_all=True)
            self.node.pack_end(self.accel_node, False, False, 0)
        if self.entries:
            arrow = Gtk.Image.new_from_icon_name("pan-end-symbolic", Gtk.IconSize.MENU)
            self.node.pack_end(arrow, False, False, 0)
            arrow.set_margin_start(10)

    def set_enabled(self, enabled):
        """Greys the item out when its application has disabled it (Paste with nothing to paste): it's skipped
        by the arrow keys, and does nothing when chosen, as in other menus. Submenus stay enabled."""
        self.enabled = enabled or bool(self.entries)
        self.set_sensitive(self.enabled)

    def show_shortcut(self, shortcuts):
        """Shows the item's keyboard shortcut next to it, in its tooltip, or not at all."""
        if self.accel_node is None:
            return
        self.accel_node.set_visible(shortcuts == SHORTCUTS_SHOW)
        self.set_tooltip_text(_("Shortcut: {shortcut}").format(shortcut=self.accel_label)
                              if shortcuts == SHORTCUTS_TOOLTIP else None)

    def set_selected(self, selected):
        if selected:
            self.node.set_state_flags(Gtk.StateFlags.PRELIGHT, False)
        else:
            self.node.unset_state_flags(Gtk.StateFlags.PRELIGHT)

    def matches(self, keyval):
        """Whether this item's access key (the underlined letter) is this key."""
        mnemonic = self.label.get_mnemonic_keyval()
        return mnemonic != Gdk.KEY_VoidSymbol and Gdk.keyval_to_lower(mnemonic) == Gdk.keyval_to_lower(keyval)


class BuffetColumn(Gtk.Box):
    """One menu of the buffet menu: its title and its items. A submenu is a column without a title."""
    __gtype_name__ = "BuffetColumn"

    def __init__(self, title, entries, path, buffet):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.START)
        toggle_space = any(entry[0] == "check" or (entry[0] == "file" and entry[3] is not None)
                           for entry in entries)
        self.title = title
        if title:
            heading = Gtk.Label(label=plain(title), xalign=0)
            heading.get_style_context().add_class("buffet-heading")
            if toggle_space:
                heading.set_margin_start(TOGGLE_WIDTH)
            self.pack_start(heading, False, False, 0)
        self.items = []
        for entry in entries:
            if entry[0] == "sep":
                # Shorter than the column, so it doesn't run into the lines of the next column
                self.pack_start(Gtk.Separator(margin_start=3, margin_end=3), False, False, 0)
                continue
            item = BuffetItem(entry, path + ([plain(title)] if title else []), self, toggle_space)
            buffet.connect_item(item)
            self.pack_start(item, False, False, 0)
            self.items.append(item)

    def matches(self, keyval):
        """Whether this menu's access key (the underlined letter of its title) is this key."""
        if "_" not in self.title.replace("__", ""):
            return False
        letter = self.title.replace("__", "").split("_", 1)[1][0]
        return Gdk.keyval_to_lower(keyval) == Gdk.unicode_to_keyval(ord(letter.lower()))


class BuffetPopup(Gtk.Window):
    """The pop-up window that holds the buffet menu, or one of its submenus."""
    __gtype_name__ = "BuffetPopup"

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_type_hint(Gdk.WindowTypeHint.DROPDOWN_MENU)
        self.node = MenuNode(orientation=Gtk.Orientation.VERTICAL)
        self.node.get_style_context().add_class("buffet")
        self.add(self.node)

    def set_content(self, widget):
        for child in self.node.get_children():
            self.node.remove(child)
        self.node.add(widget)
        self.node.show_all()
        self.resize(1, 1)


def screen_rect(widget):
    """Where a widget is on the screen, as (x, y, width, height)."""
    toplevel = widget.get_toplevel()
    origin = toplevel.get_window().get_origin()
    x, y = widget.translate_coordinates(toplevel, 0, 0)
    return origin[-2] + x, origin[-1] + y, widget.get_allocated_width(), widget.get_allocated_height()


def on_wayland(widget):
    """Whether GTK is running on Wayland itself (not through XWayland)."""
    return type(widget.get_display()).__name__ == "GdkWaylandDisplay"


def rectangle(x, y, width, height):
    rect = Gdk.Rectangle()
    rect.x, rect.y, rect.width, rect.height = x, y, width, height
    return rect


class RectPointer:
    """A rectangle from the moved-to-rect signal, which PyGObject passes as a bare pointer."""

    def __init__(self, pointer):
        self.x, self.y, self.width, self.height = (ctypes.c_int * 4).from_address(pointer)


class ScreenMeasure:
    """Where the usable part of the screen is, measured on Wayland, where a program isn't told where its window is.

    Two invisible one-pixel pop-ups ask to open far past the top-left and the bottom-right corners of the
    screen; the window manager slides each one back onto the usable area (the screen less its panels), and
    says where it put it, relative to the window. done() is called with that area as a Gdk.Rectangle in the
    window's coordinates, or with None if the window manager doesn't slide pop-ups or doesn't answer."""

    def __init__(self, window, done):
        self.window = window
        self.done = done
        self.corners = []
        self.probe = None
        self.timeout = None
        self.measure(-1)

    def measure(self, sign):
        probe = Gtk.Window(type=Gtk.WindowType.POPUP)
        probe.set_type_hint(Gdk.WindowTypeHint.DROPDOWN_MENU)
        probe.set_transient_for(self.window)
        probe.set_app_paintable(True)
        visual = probe.get_screen().get_rgba_visual()
        if visual is not None:
            probe.set_visual(visual)
        probe.connect("draw", self.on_draw)
        probe.set_size_request(1, 1)
        probe.realize()
        far = sign * MEASURE_FAR
        probe.get_window().connect("moved-to-rect", self.on_moved, far)
        probe.get_window().move_to_rect(rectangle(0, 0, 1, 1), Gdk.Gravity.NORTH_WEST, Gdk.Gravity.NORTH_WEST,
                                        Gdk.AnchorHints.SLIDE, far, far)
        self.probe = probe
        self.timeout = GLib.timeout_add(MEASURE_TIMEOUT_MS, self.finish, None)
        probe.show()

    @staticmethod
    def on_draw(_probe, cr):
        cr.set_operator(0)      # CLEAR: nothing to see
        cr.paint()
        return True

    def on_moved(self, _window, _flipped, final, _flipped_x, _flipped_y, far):
        final = RectPointer(final)
        if self.timeout is None:
            return
        GLib.source_remove(self.timeout)
        self.timeout = None
        probe, self.probe = self.probe, None
        GLib.idle_add(lambda: probe.destroy() and False)
        if (final.x, final.y) == (far, far):
            # Not slid: this window manager can't say where the screen is
            GLib.idle_add(self.finish, None)
            return
        self.corners.append((final.x, final.y))
        if len(self.corners) == 1:
            GLib.idle_add(lambda: self.measure(1) and False)
        else:
            (left, top), (right, bottom) = self.corners
            GLib.idle_add(self.finish, rectangle(left, top, right + 1 - left, bottom + 1 - top))

    def finish(self, area):
        if self.timeout is not None:
            GLib.source_remove(self.timeout)
            self.timeout = None
        if self.probe is not None:
            self.probe.destroy()
            self.probe = None
        done, self.done = self.done, None
        if done is not None:
            done(area)
        return False


class Level:
    """An open submenu: the item it belongs to, its column, and its pop-up window."""

    def __init__(self, parent, column, popup):
        self.parent = parent
        self.column = column
        self.popup = popup


def scrolling(widget, max_width, max_height):
    """The widget itself if it fits in this size, or else the widget in a box that scrolls."""
    widget.show_all()
    width, height = widget.get_preferred_width()[1], widget.get_preferred_height()[1]
    if width <= max_width and height <= max_height:
        return widget
    # As big as the widget, up to the maximum. Its smallest size too: a pop-up that's already shown shrinks
    # to the smallest size of its contents.
    scrolled = Gtk.ScrolledWindow(min_content_width=min(width, max_width), min_content_height=min(height, max_height),
                                  max_content_width=max_width, max_content_height=max_height)
    scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scrolled.add(widget)
    return scrolled


class BuffetMenu:
    """Every menu of an application at once, side by side in columns, in a pop-up under a header bar button.

    The columns are put in rows according to the layout (see LAYOUT_EQUAL) and how wide the rows can be (see
    WIDTH_WINDOW), lined up in rows or stacked up (see ROWS_LINED). The menu lines up with the right edge of the window, like other header bar menus, unless
    it's wider than the window: then it starts at the left edge of the window and sticks out past its right
    edge. When the menus can't all fit on the screen, the menu scrolls."""

    def __init__(self, button, header, menus, on_chosen, on_opened, layout=None, fixed_per_row=4):
        self.button = button
        self.header = header
        self.on_chosen = on_chosen
        self.on_opened = on_opened
        # Whether choosing a check box or radio button item leaves the menu open (see set_toggles_stay_open())
        self.toggles_stay_open = False
        self.layout = layout
        self.fixed_per_row = fixed_per_row
        self.width = WIDTH_WINDOW
        self.rows = ROWS_LINED
        self.no_room = NO_ROOM_MOVE
        self.on_layout_chosen = None   # called with the layout when the menu picks one for itself
        self.per_row = len(menus)
        self.mode = MODE_FULL
        self.is_open = False
        self.access_keys = False
        self.selected = None
        self.disabled = set()   # the items the application has disabled, by their paths ("Edit → Paste")
        self.shortcut_keys = None   # the keyboard shortcut that opens the menu, as (key, modifiers): it closes it too
        # The Buffet button at the left of the header bar: the menu opens from the left then (see place())
        self.button_at_start = False
        self.pointer = None     # where the mouse pointer was last seen, on the screen
        self.levels = []        # the open submenus, from the outermost
        self.sub_popups = []    # a pop-up window for each depth of submenu, kept for the next time
        self.shortcuts = SHORTCUTS_SHOW
        # On Wayland itself, the pop-ups are attached to the window, and placed in its coordinates (see place_popup())
        self.native = on_wayland(header)
        self.origins = {}       # on Wayland: each pop-up's Gdk window, and where it is in the window's coordinates
        self.screen = None      # on Wayland: the usable part of the screen, in the window's coordinates
        self.measured = False   # on Wayland: whether the window manager said where that is
        self.opening = 0        # on Wayland: counts the openings, which wait for the screen to be measured
        self.pointer_moved = False  # on Wayland: whether the pointer has moved over the menu since it opened
        self.columns = [BuffetColumn(title, entries, [], self) for title, entries in menus]
        self.places = {}   # column: (row, position in the row)

        self.popup = BuffetPopup()
        self.popup.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.popup.connect("button-press-event", self.on_press_outside)
        self.popup.connect("key-press-event", self.on_key_press)
        self.popup.connect("key-release-event", self.on_key_release)
        self.popup.add_events(Gdk.EventMask.BUTTON_RELEASE_MASK)
        self.popup.connect("button-release-event", self.on_release_elsewhere)
        if self.native:
            self.watch_popup(self.popup)
            self.popup.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
            self.popup.connect("motion-notify-event", self.on_motion)

        # Shown only when the menu has to cover the header bar: the Buffet icon, where the header bar's one is
        # hidden under the menu, to close it
        self.cover_bar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, no_show_all=True)
        self.cover_button = Gtk.Button(tooltip_text=_("Close the menu"), halign=Gtk.Align.START, margin_top=4,
                                       margin_bottom=4)
        self.cover_button.set_image(Gtk.Image.new_from_icon_name("buffet-menu-symbolic", Gtk.IconSize.BUTTON))
        self.cover_button.connect("clicked", lambda _button: self.close())
        self.cover_bar.pack_start(self.cover_button, False, False, 0)
        self.cover_bar.pack_start(Gtk.Separator(), False, False, 0)
        for child in self.cover_bar.get_children():
            child.show_all()

        # Start with one row, so that the columns are in the menu and get its style before they're measured
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.content.pack_start(self.cover_bar, False, False, 0)
        self.body = self.make_grid(len(self.columns))
        self.content.pack_start(self.body, False, False, 0)
        self.popup.set_content(self.content)

    def connect_item(self, item):
        item.show_shortcut(self.shortcuts)
        item.set_enabled(" → ".join(item.path) not in self.disabled)
        item.connect("enter-notify-event", self.on_item_enter)
        item.connect("leave-notify-event", self.on_item_leave)
        item.connect("button-press-event", lambda *_: True)
        item.connect("button-release-event", self.on_item_release)

    # Opening and closing

    def open(self, keyboard=False, column=None):
        if self.is_open:
            return
        self.is_open = True
        if self.native:
            # The screen is measured first (see ScreenMeasure): the menu is laid out and placed from that
            self.opening += 1
            opening, event = self.opening, Gtk.get_current_event()
            ScreenMeasure(self.header.get_toplevel(),
                          lambda area: self.open_native(keyboard, column, event, opening, area))
            return
        self.style_headings()
        self.lay_out()
        self.place()
        self.popup.show_all()
        self.show_access_keys(keyboard)
        self.set_button_active(True)
        # Like a GTK menu, take all the mouse and keyboard events while open, so a click elsewhere closes it
        window = self.popup.get_window()
        self.grab_input(GRAB_TRIES)
        self.popup.grab_add()
        self.pointer = tuple(window.get_display().get_default_seat().get_pointer().get_position()[1:])
        if keyboard:
            self.select(self.first_enabled((column or self.columns[0]).items) or self.first_enabled(self.main_items()))
        self.on_opened()

    def open_native(self, keyboard, column, event, opening, area):
        """Opens the menu on Wayland, once the screen is measured: a pop-up attached to the window, which takes the
        mouse and keyboard as it's shown (the window manager closes it on a click in another program)."""
        if not self.is_open or opening != self.opening:
            return      # closed again meanwhile
        self.measured = area is not None
        self.screen = area
        self.style_headings()
        self.lay_out()
        self.place()
        self.show_access_keys(keyboard)
        self.set_button_active(True)
        if not self.grab_popup(self.popup, event):
            self.close()
            return
        self.popup.grab_add()
        self.pointer_moved = False
        toplevel = self.header.get_toplevel().get_window()
        pointer = toplevel.get_display().get_default_seat().get_pointer()
        self.pointer = tuple(int(v) for v in toplevel.get_device_position(pointer)[1:3])
        if keyboard:
            self.select(self.first_enabled((column or self.columns[0]).items) or self.first_enabled(self.main_items()))
        self.on_opened()

    def grab_popup(self, popup, event=None):
        """On Wayland: shows a pop-up as it takes the mouse and keyboard. It must be shown from inside the grab:
        shown first, Wayland makes it a pop-up that can't take them, nor have submenus."""
        popup.node.show_all()
        window = popup.get_window()
        status = window.get_display().get_default_seat().grab(
            window, Gdk.SeatCapabilities.ALL, True, None, event or Gtk.get_current_event(),
            lambda _seat, _window, *_data: popup.show(), None)
        return status == Gdk.GrabStatus.SUCCESS

    def clear_hover(self):
        """On Wayland: the button doesn't learn that the pointer left it while the menu had the mouse, so it would
        stay highlighted after the menu closes, unless the pointer is still on it (closing the menu with it)."""
        toplevel = self.button.get_toplevel().get_window()
        if toplevel is None:
            return
        pointer = toplevel.get_display().get_default_seat().get_pointer()
        under = pointer.get_window_at_position()[0]
        if under is not None and under.get_toplevel() == toplevel:
            x, y = toplevel.get_device_position(pointer)[1:3]
            bx, by = self.button.translate_coordinates(self.button.get_toplevel(), 0, 0)
            if bx <= x < bx + self.button.get_allocated_width() and by <= y < by + self.button.get_allocated_height():
                return
        self.button.unset_state_flags(Gtk.StateFlags.PRELIGHT)

    def watch_popup(self, popup):
        """On Wayland: notices when the window manager closes the menu itself (a click in another program)."""
        popup.connect("window-state-event", self.on_window_state)

    def on_window_state(self, popup, event):
        withdrawn = event.changed_mask & event.new_window_state & Gdk.WindowState.WITHDRAWN
        if withdrawn and self.is_open and (popup is self.popup or any(level.popup is popup for level in self.levels)):
            # Release the grabs too: otherwise the hidden menu keeps the mouse, and the window can't be moved
            self.close()
        return False

    def grab_input(self, tries):
        """Takes the mouse and keyboard. Opened with a keyboard shortcut, the keys may still be held, and the
        window manager may have the keyboard for a moment: tried again a few times, and if it still can't have
        them, the menu closes, as it would otherwise stay open, with no click or key to close it."""
        if not self.is_open:
            return False
        window = self.popup.get_window()
        status = window.get_display().get_default_seat().grab(window, Gdk.SeatCapabilities.ALL, True, None,
                                                               Gtk.get_current_event(), None, None)
        if status == Gdk.GrabStatus.SUCCESS:
            return False
        if tries > 1:
            GLib.timeout_add(GRAB_RETRY_MS, self.grab_input, tries - 1)
        else:
            self.close()
        return False

    def prepare(self):
        """Lays the menu out without showing it, so that it shows at once when it opens: GTK measures the
        items and loads the fonts now. (The pop-up's window isn't set up yet: hidden, it would be given a size
        too small for its separators.)"""
        self.style_headings()
        self.lay_out()
        self.popup.get_preferred_size()

    def close(self):
        if not self.is_open:
            return
        self.is_open = False
        self.close_levels(0)
        self.select(None)
        if self.native:
            self.clear_hover()
        self.popup.grab_remove()
        self.popup.get_display().get_default_seat().ungrab()
        self.popup.hide()
        self.set_button_active(False)

    def set_layout(self, layout, fixed_per_row):
        self.layout = layout
        self.fixed_per_row = fixed_per_row

    def set_width(self, width):
        """How wide the rows of menus can be: as wide as the window, or the screen (see WIDTH_WINDOW)."""
        self.width = width

    def set_no_room(self, no_room):
        """When the menu doesn't fit below the header bar: move it up, or change its rows (see NO_ROOM_MOVE)."""
        self.no_room = no_room

    def set_rows(self, rows):
        """Whether the menus of a row line up, or stack up under the menus above them (see ROWS_LINED)."""
        self.rows = rows

    def set_shortcut(self, shortcut):
        """The keyboard shortcut that opens the menu (as "<Control><Alt>n"): pressed while it's open, it closes it."""
        key, mods = Gtk.accelerator_parse(shortcut or "")
        self.shortcut_keys = (Gdk.keyval_to_lower(key), mods) if key else None

    def set_disabled(self, paths):
        """The items that the application has disabled, by their paths ("Edit → Paste"): greyed out."""
        self.disabled = set(paths)
        for item in self.main_items() + [item for level in self.levels for item in level.column.items]:
            item.set_enabled(" → ".join(item.path) not in self.disabled)

    def set_toggles_stay_open(self, stay_open):
        """For a menu of settings: choosing a check box or radio button item ticks it and leaves the menu open,
        so several can be changed in one go; on_chosen is called at once. The menu closes as usual when an
        ordinary item is chosen, on a click outside it, on Escape, or on the Buffet button. The application
        can then show what the change did to other items with set_active(), set_disabled() and set_tooltips()."""
        self.toggles_stay_open = stay_open

    def set_active(self, active):
        """Ticks and unticks check box and radio button items, by their paths ("Sound → Record Microphone"):
        {path: True or False}. Items not named are left as they are."""
        for item in self.main_items() + [item for level in self.levels for item in level.column.items]:
            state = active.get(" → ".join(item.path))
            if item.toggle is not None and state is not None and item.toggle.active != state:
                item.toggle.set_active(state)

    def set_tooltips(self, tooltips):
        """Tooltips for items, by their paths ("Video → GIF"), such as why one is greyed out."""
        for column in self.columns:
            for item in column.items:
                tip = tooltips.get(" → ".join(item.path))
                if tip or item.accel_node is None:
                    item.set_tooltip_text(tip)

    def set_shortcuts(self, shortcuts):
        """Shows the keyboard shortcuts next to the items, in tooltips, or not at all (see SHORTCUTS_SHOW)."""
        self.shortcuts = shortcuts
        for column in self.columns:
            for item in column.items:
                item.show_shortcut(shortcuts)

    def lay_out(self):
        """Puts the menus in the pop-up, in rows of columns, as many to a row as the layout asks for. If they
        don't fit on the screen, they scroll."""
        if self.layout is None:
            # Not chosen yet: one row for an application with a few menus, two rows for more. Kept from now on.
            self.layout = LAYOUT_EQUAL if len(self.columns) <= STARTING_ONE_ROW_MENUS else LAYOUT_TWO_ROWS
            if self.on_layout_chosen:
                self.on_layout_chosen(self.layout)
        self.per_row = self.menus_per_row()
        width, height = self.grid_size(self.per_row)
        workarea = self.workarea()
        fits = width <= workarea.width - MENU_FRAME and height <= workarea.height - MENU_FRAME
        self.mode = MODE_FULL if fits else MODE_SCROLL
        grid = self.make_grid(self.per_row)
        if self.mode == MODE_SCROLL:
            # Room left for the Buffet icon at the top, in case the menu covers the header bar
            body = scrolling(grid, workarea.width - MENU_FRAME, workarea.height - MENU_FRAME - COVER_BAR_ROOM)
        else:
            body = grid
        self.content.remove(self.body)
        self.body = body
        self.content.pack_start(body, False, False, 0)
        body.show_all()

    def positions(self, per_row):
        """Where each menu goes in rows of this many, as (row, column of the grid). A last row with fewer menus
        lines up on the right."""
        count = len(self.columns)
        last_row = (count - 1) // per_row * per_row
        shift = per_row - (count - last_row)
        return [(index // per_row, index % per_row + (shift if index >= last_row else 0)) for index in range(count)]

    def packed_positions(self, per_row):
        """Where each menu goes when packed, as (place in its column, column of the grid). The first row goes across
        the top as usual (File, Edit, View… where they're expected), then each menu, in order, goes under the
        column that is shortest so far, if that saves at least PACKED_TOLERANCE_ITEMS items' height over where
        plain stacking would put it; ties go to the right. Only the menus' heights count, never where the window
        is, so the arrangement only changes with the number of menus per row, or a menu's length."""
        item = next((column.items[0] for column in self.columns if column.items), None)
        tolerance = PACKED_TOLERANCE_ITEMS * (item.get_preferred_height()[1] if item else 0)
        plain = self.positions(per_row)
        menu_heights = [column.get_preferred_height()[1] for column in self.columns]
        heights = [0] * per_row
        depths = [0] * per_row
        packed = []
        for height, (row, position) in zip(menu_heights, plain):
            if row > 0:
                shortest = min(range(per_row), key=lambda place: (heights[place], -place))
                if heights[position] - heights[shortest] >= tolerance:
                    position = shortest
            packed.append((depths[position], position))
            depths[position] += 1
            heights[position] += height
        # Placed one at a time, it can end up taller than plain stacking (a long menu moved under a long column):
        # then plain stacking it is
        plain_heights = [0] * per_row
        for height, (_row, position) in zip(menu_heights, plain):
            plain_heights[position] += height
        return packed if max(heights) < max(plain_heights) else plain

    def placed(self, per_row):
        """Where each menu goes in rows of this many: packed (packed_positions()), or in rows (positions())."""
        return self.packed_positions(per_row) if self.rows == ROWS_PACKED else self.positions(per_row)

    def make_grid(self, per_row):
        """The menus in rows of this many, lined up in rows or stacked up (or packed) in the columns of the grid."""
        for column in self.columns:
            if column.get_parent():
                column.get_parent().remove(column)
        positions = self.placed(per_row)
        self.places = dict(zip(self.columns, positions))
        if self.rows in (ROWS_STACKED, ROWS_PACKED):
            # Each menu right under the one above it
            grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            stacks = [Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.START) for _ in range(per_row)]
            for column, (_row, position) in zip(self.columns, positions):
                if stacks[position].get_children():
                    stacks[position].pack_start(Gtk.Separator(margin_start=3, margin_end=3), False, False, 0)
                stacks[position].pack_start(column, False, False, 0)
            for stack in stacks:
                grid.pack_start(stack, False, False, 0)
            return grid
        grid = Gtk.Grid()
        for row in range(1, positions[-1][0] + 1):
            grid.attach(Gtk.Separator(), 0, 2 * row - 1, per_row, 1)
        for column, (row, position) in zip(self.columns, positions):
            grid.attach(column, position, 2 * row, 1, 1)
        return grid

    def grid_size(self, per_row):
        """About how big the menus are in rows of this many: each column of the grid is as wide as the widest
        menu in it, and each row as tall as its tallest menu, or each column as tall as its stack of menus."""
        positions = self.placed(per_row)
        column_widths = [0] * per_row
        column_heights = [0] * per_row
        row_heights = [0] * (max(row for row, _position in positions) + 1)
        for column, (row, position) in zip(self.columns, positions):
            width, height = column.get_preferred_width()[1], column.get_preferred_height()[1]
            column_widths[position] = max(column_widths[position], width)
            column_heights[position] += height
            row_heights[row] = max(row_heights[row], height)
        return sum(column_widths), max(column_heights) if self.rows in (ROWS_STACKED, ROWS_PACKED) else sum(row_heights)

    def menus_per_row(self):
        """How many menus to put in each row, for the layout. To move the menu up when it doesn't fit below the
        header bar (see place()):
        1. its first choice that fits in the width (the window's or the screen's), below the header bar, or
           else above it
        2. or else its first choice that fits in the width and on the screen: over the header bar, with the
           Buffet icon at its top
        3. or else, when that's too tall for the screen, the fewest rows wider than the window that fit on it
        To change its rows instead, below the header bar, or else above it, or else over it: its first choice
        that fits in the width there, or else the fewest rows wider than the window that fit there.
        Either way, when the menus are too tall for the screen anyway, its first choice that fits in the width:
        the menu scrolls."""
        sizes = {}

        def size(per_row):
            if per_row not in sizes:
                sizes[per_row] = self.grid_size(per_row)
            return sizes[per_row]

        choices = self.layout_choices()
        workarea = self.workarea()
        _left, top, window_width, header_height = self.header_rect()
        screen_width = workarea.width - MENU_FRAME
        target = window_width if self.width == WIDTH_WINDOW else screen_width
        below = workarea.y + workarea.height - (top + header_height) - MENU_FRAME
        above = top - workarea.y - MENU_FRAME
        over = workarea.height - MENU_FRAME - COVER_BAR_ROOM

        def fitting(room):
            return [per_row for per_row in choices if size(per_row)[0] <= screen_width and size(per_row)[1] <= room]

        def narrowest(per_rows):
            return min(per_rows, key=lambda per_row: size(per_row)[0])

        if self.no_room == NO_ROOM_ROWS:
            for room in (below, above, over):
                in_width = [per_row for per_row in fitting(room) if size(per_row)[0] <= target]
                if in_width or fitting(room):
                    return in_width[0] if in_width else narrowest(fitting(room))
        else:
            for room in (below, above, over):
                in_width = [per_row for per_row in fitting(room) if size(per_row)[0] <= target]
                if in_width:
                    return in_width[0]
            for room in (below, above, over):
                if fitting(room):
                    return narrowest(fitting(room))
        for per_row in choices:
            if size(per_row)[0] <= target:
                return per_row
        on_screen = [per_row for per_row in choices if size(per_row)[0] <= screen_width]
        return min(on_screen or choices, key=lambda per_row: size(per_row)[0])

    def layout_choices(self):
        """The numbers of menus per row that the layout allows, from the one it prefers."""
        count = len(self.columns)
        if self.layout == LAYOUT_FIXED:
            return [max(1, min(self.fixed_per_row, count))]
        if self.layout == LAYOUT_FILL:
            # As many in each row as fit: the last row has the rest
            return list(range(count, 0, -1))
        # As few rows as fit, with as many menus in each, as evenly as possible: 7 menus in two rows are 4 + 3
        first_rows = 2 if self.layout == LAYOUT_TWO_ROWS and count > 1 else 1
        return sorted({-(-count // rows) for rows in range(first_rows, count + 1)}, reverse=True)

    def layout_name(self):
        """The layout, in words."""
        return {LAYOUT_EQUAL: "one row, then equal rows", LAYOUT_FILL: "one row, then fill each row",
                LAYOUT_TWO_ROWS: "two rows", LAYOUT_FIXED: "fixed", None: "not chosen yet"}[self.layout]

    def place(self):
        """Puts the pop-up below the header bar if it fits there, else above it, else over it with the Buffet
        icon at its top, where the header bar's icon is hidden. It lines up with the right edge of the window,
        or with its left edge if the menu is wider than the window, and stays on the screen."""
        left, top, width, height = self.header_rect()
        workarea = self.workarea()
        bottom = workarea.y + workarea.height
        self.cover_bar.hide()
        # Shrinks the pop-up to the menu, which may have become smaller since it was last shown
        self.popup.resize(1, 1)
        size = self.popup.get_preferred_size()[1]
        x = left + width - size.width if size.width <= width and not self.button_at_start else left
        x = max(workarea.x, min(x, workarea.x + workarea.width - size.width))
        if top + height + size.height <= bottom:
            y = top + height
        elif size.height <= top - workarea.y:
            y = top - size.height
        else:
            # Under the header bar's button, so that the Buffet icon takes its place
            self.cover_button.set_margin_start(max(0, self.button_rect()[0] - x))
            self.cover_bar.show()
            size = self.popup.get_preferred_size()[1]
            y = max(workarea.y, bottom - size.height)
        self.place_popup(self.popup, self.header, x, y)

    def place_popup(self, popup, anchor, x, y):
        """Puts a pop-up at (x, y): on the screen, or on Wayland, in the window's coordinates, attached to the
        window or the pop-up that the anchor (the header bar, or a submenu's item) is in."""
        if not self.native:
            popup.move(x, y)
            return
        parent = anchor.get_toplevel()
        popup.set_transient_for(parent)
        popup.realize()
        # From a corner of the anchor, which is inside its window, as Wayland asks
        ax, ay = anchor.translate_coordinates(parent, 0, 0)
        px, py = self.origins.get(parent.get_window(), (0, 0))
        hints = Gdk.AnchorHints.SLIDE
        if not self.measured:
            # Placed without knowing where the screen is: the window manager keeps it on the screen, if it can
            hints |= Gdk.AnchorHints.FLIP
        self.origins[popup.get_window()] = (x, y)
        if not getattr(popup, "watching_moves", False):
            popup.get_window().connect("moved-to-rect", self.on_popup_moved, parent.get_window())
            popup.watching_moves = True
        popup.get_window().move_to_rect(rectangle(ax, ay, 1, 1), Gdk.Gravity.NORTH_WEST, Gdk.Gravity.NORTH_WEST,
                                        hints, x - px - ax, y - py - ay)

    def on_popup_moved(self, window, _flipped, final, _flipped_x, _flipped_y, parent):
        """On Wayland: where the window manager put a pop-up, if it moved it."""
        final = RectPointer(final)
        px, py = self.origins.get(parent, (0, 0))
        self.origins[window] = (px + final.x, py + final.y)

    def rect_of(self, widget):
        """Where a widget is, as (x, y, width, height): on the screen, or on Wayland, in the window's coordinates."""
        if not self.native:
            return screen_rect(widget)
        toplevel = widget.get_toplevel()
        x, y = widget.translate_coordinates(toplevel, 0, 0)
        ox, oy = self.origins.get(toplevel.get_window(), (0, 0))
        return ox + x, oy + y, widget.get_allocated_width(), widget.get_allocated_height()

    def event_point(self, event):
        """Where a mouse event happened: on the screen, or on Wayland, in the window's coordinates."""
        if not self.native:
            return int(event.x_root), int(event.y_root)
        window, x, y = event.window, event.x, event.y
        while window is not None and window.get_window_type() == Gdk.WindowType.CHILD:
            dx, dy = window.get_position()
            x, y = x + dx, y + dy
            window = window.get_parent()
        ox, oy = self.origins.get(window, (0, 0))
        return int(ox + x), int(oy + y)

    # Where the menu belongs. A program that shows the menu of another application's window replaces these.

    def header_rect(self):
        """Where the header bar is on the screen, as (x, y, width, height)."""
        return self.rect_of(self.header)

    def button_rect(self):
        """Where the button that opens the menu is on the screen, as (x, y, width, height)."""
        return self.rect_of(self.button)

    def set_button_active(self, active):
        self.button.set_active(active)

    def workarea(self):
        if self.native:
            return self.screen if self.screen is not None else self.guessed_screen()
        display = self.header.get_display()
        window = self.header.get_toplevel().get_window()
        monitor = display.get_monitor_at_window(window) if window else display.get_monitor(0)
        return monitor.get_workarea()

    def guessed_screen(self):
        """On Wayland, when the window manager doesn't say where the screen is: the monitor's size, as if the
        window were in its top-left corner."""
        display = self.header.get_display()
        window = self.header.get_toplevel().get_window()
        monitor = display.get_monitor_at_window(window) if window else display.get_monitor(0)
        area = monitor.get_workarea()
        return rectangle(0, 0, area.width, area.height)

    def style_headings(self):
        """Makes the menu titles 2 px larger than the items, and darker on a light theme (lighter on a dark
        one), unless the theme sets their colour itself. Each time the menu opens, from the theme's colours as they
        are then: the theme may have changed since (from light to dark)."""
        global heading_css
        # A new menu item's label, in a new pop-up: the menu's own items may have kept their style from before a
        # change of theme, while their pop-up was hidden
        popup = BuffetPopup()
        item = ItemNode()
        label = Gtk.Label(label="Item")
        item.add(label)
        popup.node.add(item)
        style = label.get_style_context()
        found, color = style.lookup_color(HEADING_COLOR)
        if not found:
            color = style.get_color(Gtk.StateFlags.NORMAL)
            lightness = 0.2126 * color.red + 0.7152 * color.green + 0.0722 * color.blue
            target = 0.0 if lightness < 0.5 else 1.0   # dark text on a light theme: go darker
            for part in ("red", "green", "blue"):
                value = getattr(color, part)
                setattr(color, part, value + (target - value) * 0.5)
        font = style.get_property("font", Gtk.StateFlags.NORMAL)
        size = font.get_size() / Pango.SCALE
        size = f"{size + HEADING_GROWTH_PX}px" if font.get_size_is_absolute() else \
               f"{size + HEADING_GROWTH_PX * 0.75:.1f}pt"
        popup.destroy()
        css = f"menu.buffet .buffet-heading {{ color: {color.to_string()}; font-size: {size}; }}"
        # Only when it's changed: GTK restyles every window when a style is loaded
        if css != heading_css:
            heading_css = css
            heading_style.load_from_data(css.encode())

    # Submenus

    def depth(self, column):
        """How many submenus deep a column is: 0 for the menus themselves, 1 for their submenus..."""
        for index, level in enumerate(self.levels):
            if level.column is column:
                return index + 1
        return 0

    def is_parent(self, item):
        return any(level.parent is item for level in self.levels)

    def sub_popup(self, depth):
        """The pop-up window for submenus this deep. Each one goes in its own window group, so that the grab of
        the main pop-up doesn't take its pointer motion; its clicks still go to the main pop-up (see
        on_release_elsewhere())."""
        while len(self.sub_popups) <= depth:
            popup = BuffetPopup()
            Gtk.WindowGroup().add_window(popup)
            if self.native:
                # On Wayland the innermost submenu has the keyboard, and the window manager closes them all
                popup.connect("key-press-event", self.on_key_press)
                popup.connect("key-release-event", self.on_key_release)
                popup.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
                popup.connect("button-press-event", self.on_press_outside)
                self.watch_popup(popup)
                popup.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
                popup.connect("motion-notify-event", self.on_motion)
            self.sub_popups.append(popup)
        return self.sub_popups[depth]

    def open_submenu(self, item, select_first=False):
        depth = self.depth(item.column)
        if not (len(self.levels) > depth and self.levels[depth].parent is item):
            self.close_levels(depth)
            if not item.entries:
                return
            column = BuffetColumn(None, item.entries, item.path, self)
            popup = self.sub_popup(depth)
            workarea = self.workarea()
            popup.set_content(scrolling(column, workarea.width, workarea.height - MENU_FRAME))
            size = popup.get_preferred_size()[1]
            x, y, width, height = self.rect_of(item)
            right, bottom = workarea.x + workarea.width, workarea.y + workarea.height
            if x + width + size.width > right:
                # To the right of the item, or to its left if there's no room on the right
                x -= size.width
            else:
                x += width
            y = max(workarea.y, min(y, bottom - size.height))
            self.place_popup(popup, item, x, y)
            self.levels.append(Level(item, column, popup))
            if not self.native:
                popup.show_all()
            elif not self.grab_popup(popup):
                self.levels.pop()
                return
            self.show_access_keys(self.access_keys)
        if select_first and self.first_enabled(self.levels[depth].column.items):
            self.select(self.first_enabled(self.levels[depth].column.items))

    def close_levels(self, depth):
        """Closes the submenus this deep and deeper."""
        while len(self.levels) > depth:
            level = self.levels.pop()
            level.popup.hide()
            if self.selected is not None and self.selected.column is level.column:
                # Back to the item that the submenu belongs to
                self.selected = level.parent
            elif level.parent is not self.selected:
                level.parent.set_selected(False)

    def close_submenu(self):
        """Closes the innermost submenu."""
        if self.levels:
            self.close_levels(len(self.levels) - 1)

    # Choosing

    def select(self, item):
        if self.selected is not None and self.selected is not item and not self.is_parent(self.selected):
            self.selected.set_selected(False)
        self.selected = item
        if item is not None:
            item.set_selected(True)
            scroll_to(item)

    def activate(self, item):
        if not item.enabled:
            return
        if item.entries:
            self.open_submenu(item, select_first=True)
            return
        if isinstance(item.toggle, RadioNode):
            for other in item.column.items:
                if isinstance(other.toggle, RadioNode):
                    other.toggle.set_active(other is item)
        elif item.toggle:
            item.toggle.set_active(not item.toggle.active)
        if item.toggle is not None and self.toggles_stay_open:
            # A setting: ticked in place, and the menu stays open for the next one
            self.on_chosen(" → ".join(item.path), item.accel)
            return
        self.close()
        self.on_chosen(" → ".join(item.path), item.accel)

    # Mouse

    def on_item_enter(self, item, event):
        # Only when the pointer moves onto the item, not when the item moves under it as the menu scrolls or
        # changes, as in other menus
        if self.native and not self.pointer_moved:
            # On Wayland, GTK sends one as the menu opens, with the pointer worked out from where it thinks
            # the window is on the screen, which it doesn't know: often an item the pointer isn't on
            return False
        pointer = self.event_point(event)
        if pointer == self.pointer:
            return False
        self.pointer = pointer
        depth = self.depth(item.column)
        if len(self.levels) > depth and self.levels[depth].parent is not item:
            self.close_levels(depth)
        if item.entries:
            self.open_submenu(item)
        self.select(item)
        return False

    def on_motion(self, _popup, event):
        """On Wayland: the first time the pointer moves over the menu, the item under it is the one it's on."""
        if not self.pointer_moved:
            self.pointer_moved = True
            x, y = self.event_point(event)
            items = [item for level in reversed(self.levels) for item in level.column.items] + self.main_items()
            for item in items:
                if item.get_mapped():
                    ix, iy, width, height = self.rect_of(item)
                    if ix <= x < ix + width and iy <= y < iy + height:
                        self.on_item_enter(item, event)
                        break
        return False

    def on_item_leave(self, item, event):
        if event.detail != Gdk.NotifyType.INFERIOR and self.selected is item and not self.is_parent(item):
            self.select(None)
        return False

    def on_item_release(self, item, event):
        if event.button == Gdk.BUTTON_PRIMARY:
            self.activate(item)
        return True

    def on_press_outside(self, _popup, event):
        # Clicks elsewhere, and on the submenus, arrive here because of the grab
        popups = [self.popup] + [level.popup for level in self.levels]
        if self.native:
            # On Wayland, the window manager closes the menu on a click in another program; a click in this
            # one's own window (the Buffet button too) closes it here. GTK gives the click to the menu, as if
            # it were on it: the window it's really on is the one under the pointer
            under = event.get_device().get_window_at_position()[0] if event.get_device() else None
            window = under.get_toplevel() if under is not None else None
            if window not in [popup.get_window() for popup in popups]:
                self.close()
            return True
        if not any(self.on_popup(popup, event.x_root, event.y_root) for popup in popups):
            self.close()
        return True

    def on_release_elsewhere(self, _popup, event):
        """Chooses the item under the mouse, for clicks that the grab sends here instead of to the item. (Not on
        Wayland, where each submenu takes the mouse itself, so its items get their clicks.)"""
        if event.button == Gdk.BUTTON_PRIMARY and not self.native:
            items = [item for level in reversed(self.levels) for item in level.column.items]
            for item in items + self.main_items():
                if item.get_mapped():
                    x, y, width, height = screen_rect(item)
                    if x <= event.x_root < x + width and y <= event.y_root < y + height:
                        self.activate(item)
                        break
        return True

    def main_items(self):
        return [item for column in self.columns for item in column.items]

    @staticmethod
    def on_popup(popup, x_root, y_root):
        if not popup.get_visible():
            return False
        x, y = popup.get_position()
        return x <= x_root < x + popup.get_allocated_width() and y <= y_root < y + popup.get_allocated_height()

    # Keyboard

    def on_key_press(self, _popup, event):
        key = event.keyval
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        if key in (Gdk.KEY_Alt_L, Gdk.KEY_Alt_R):
            self.show_access_keys(True)
        elif key == Gdk.KEY_F10 or (Gdk.keyval_to_lower(key), mods) == self.shortcut_keys:
            # F10, or the shortcut that opened it, closes it, as F10 closes a menu bar's menu
            self.close()
        elif key == Gdk.KEY_Escape:
            if self.levels:
                self.close_submenu()
            else:
                self.close()
        elif key in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
            self.move_vertically(-1)
        elif key in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
            self.move_vertically(1)
        elif key in (Gdk.KEY_Left, Gdk.KEY_KP_Left):
            if self.levels:
                self.close_submenu()
            else:
                self.move_sideways(-1)
        elif key in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            if self.selected is not None and self.selected.entries:
                self.open_submenu(self.selected, select_first=True)
            elif not self.levels:
                self.move_sideways(1)
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            if self.selected is not None:
                self.activate(self.selected)
        elif mods == Gdk.ModifierType.MOD1_MASK:
            # Alt+letter: go to that menu
            for column in self.columns:
                if column.matches(key) and self.first_enabled(column.items):
                    self.close_levels(0)
                    self.select(self.first_enabled(column.items))
                    break
        elif not mods:
            # A letter: choose the item with that access key in the current menu
            if self.levels:
                column = self.levels[-1].column
            elif self.selected is not None:
                column = self.selected.column
            else:
                column = self.columns[0]
            for item in column.items:
                if item.enabled and item.matches(key):
                    self.select(item)
                    self.activate(item)
                    break
        return True

    def on_key_release(self, _popup, _event):
        # GTK hides the access keys of a window when Alt is let go, but a menu opened with Alt+letter keeps them
        self.show_access_keys(self.access_keys)
        return True

    def show_access_keys(self, visible):
        """Underlines the access keys of the items, as when a menu is used from the keyboard."""
        self.access_keys = visible
        for popup in [self.popup] + self.sub_popups:
            popup.set_mnemonics_visible(visible)

    @staticmethod
    def first_enabled(items, step=1):
        """The first item that isn't greyed out, from the start (or from the end, with step -1)."""
        return next((item for item in items[::step] if item.enabled), None)

    def move_vertically(self, step):
        if self.selected is None:
            self.select(self.first_enabled(self.main_items()))
            return
        column = self.selected.column
        index = column.items.index(self.selected) + step
        # Past the greyed out items
        while 0 <= index < len(column.items) and not column.items[index].enabled:
            index += step
        if 0 <= index < len(column.items):
            self.select(column.items[index])
            return
        if column in self.places:
            # Past the end of the menu: on to the menu above or below it, in the next row
            row, position = self.places[column]
            for other, place in self.places.items():
                if place == (row + step, position) and self.first_enabled(other.items, step):
                    self.select(self.first_enabled(other.items, step))
                    return
        self.select(self.first_enabled(column.items, step) or self.selected)

    def move_sideways(self, step):
        if self.selected is None:
            self.select(self.first_enabled(self.main_items()))
            return
        current = self.selected
        column = self.columns[(self.columns.index(current.column) + step) % len(self.columns)]
        enabled = [item for item in column.items if item.enabled]
        if not enabled:
            return
        # The item of the next menu that's nearest in height to the current one
        _x, y = current.translate_coordinates(self.popup, 0, current.get_allocated_height() // 2)
        self.select(min(enabled, key=lambda item: abs(
            item.translate_coordinates(self.popup, 0, item.get_allocated_height() // 2)[1] - y)))


def scroll_to(item):
    """Scrolls the menu that the item is in, if it scrolls, so that the item can be seen."""
    scrolled = item.get_ancestor(Gtk.ScrolledWindow)
    if scrolled is None or not item.get_mapped():
        return
    # Where the item is in the whole of what scrolls, not in the part of it that can be seen
    content = scrolled.get_child()
    if isinstance(content, Gtk.Viewport):
        content = content.get_child()
    coordinates = item.translate_coordinates(content, 0, 0)
    if coordinates is None:
        return
    x, y = coordinates
    for adjustment, start, length in ((scrolled.get_vadjustment(), y, item.get_allocated_height()),
                                      (scrolled.get_hadjustment(), x, item.get_allocated_width())):
        if start < adjustment.get_value():
            adjustment.set_value(start)
        elif start + length > adjustment.get_value() + adjustment.get_page_size():
            adjustment.set_value(start + length - adjustment.get_page_size())


def set_up_style():
    """Makes the Buffet icon and the buffet menu's style available to the program's windows."""
    icons = os.path.join(HERE, "icons")
    if not os.path.exists(os.path.join(icons, "buffet-menu-symbolic.svg")):
        icons = os.path.join(GLib.get_user_cache_dir(), "buffet-menu-test")
        os.makedirs(icons, exist_ok=True)
        with open(os.path.join(icons, "buffet-menu-symbolic.svg"), "w", encoding="utf-8") as icon:
            icon.write(ICON_SVG)
    # A "-symbolic" icon is recoloured by GTK to match the theme's text colour
    Gtk.IconTheme.get_default().append_search_path(icons)
    global heading_style
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    # The headings' colour and size, which follow the theme (see BuffetMenu.style_headings())
    heading_style = Gtk.CssProvider()
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), heading_style,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
