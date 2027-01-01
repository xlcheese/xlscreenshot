"""The window's menu: a Buffet menu (buffet.py, as in xl-Calculator), with every part of the menu at once
in two columns, from the button at the left of the header bar.

The menu's items are ordinary Gtk menu items, kept in a Gtk.Menu for each part but never shown: the Buffet
menu is made from them each time it opens (their ticks, the greyed-out ones, their tooltips), and choosing
one of its items activates the Gtk item, which does the work."""

from gi.repository import Gdk, GLib, Gtk

from xlshared.i18n import _
from . import buffet

_style_ready = False


class BuffetMenuMixin:
    def _build_buffet_menu(self, parts):
        """parts: (title, Gtk.Menu) for each part of the menu, in the order the Buffet menu lays them out,
        two to a row, stacked up: the first row is the top of the two columns, and a part on its own in
        the last row goes on the right."""
        global _style_ready
        if not _style_ready:
            buffet.set_up_style()
            _style_ready = True
        self.menu_parts = parts
        self.buffet = None
        self.buffet_items = {}      # "Video → GIF": its Gtk menu item, which does the work
        self.buffet_shape = None    # what the Buffet menu was made from, to tell when it changes
        button = Gtk.ToggleButton(focus_on_click=False)
        button.set_image(Gtk.Image.new_from_icon_name("buffet-menu-symbolic", Gtk.IconSize.MENU))
        button.set_tooltip_text(_("Menu (F10)"))
        button.connect("toggled", self._on_menu_toggled)
        return button

    def _menu_entries(self, menu, path, items, disabled, tooltips):
        """The menu's items as buffet.py lists them; notes each one by its path, the greyed-out ones and
        their tooltips."""
        entries = []
        for item in menu.get_children():
            if not item.get_visible():
                continue
            if isinstance(item, Gtk.SeparatorMenuItem):
                if entries and entries[-1] != ("sep",):
                    entries.append(("sep",))
                continue
            label = item.get_label()
            if isinstance(item, Gtk.RadioMenuItem):
                entries.append(("file", label, None, item.get_active()))
            elif isinstance(item, Gtk.CheckMenuItem):
                entries.append(("check", label, None, item.get_active()))
            else:
                entries.append(("item", label, None))
            item_path = " → ".join(path + [buffet.plain(label)])
            items[item_path] = item
            if not item.get_sensitive():
                disabled.add(item_path)
            if item.get_tooltip_text():
                tooltips[item_path] = item.get_tooltip_text()
        while entries and entries[-1] == ("sep",):
            entries.pop()
        return entries

    def refresh_menu(self):
        """Makes the Buffet menu again if its items have changed since it was made."""
        parts, items, disabled, tooltips = [], {}, set(), {}
        for title, menu in self.menu_parts:
            parts.append((title, self._menu_entries(menu, [buffet.plain(title)], items, disabled, tooltips)))
        shape = (parts, sorted(disabled))
        if self.buffet is None or shape != self.buffet_shape:
            if self.buffet is not None:
                for popup in [self.buffet.popup] + self.buffet.sub_popups:
                    popup.destroy()
            self.buffet = buffet.BuffetMenu(self.menu_button, self.hb, parts, self._on_menu_chosen, lambda: None,
                                            layout=buffet.LAYOUT_FIXED, fixed_per_row=2)
            self.buffet.button_at_start = True
            self.buffet.set_width(buffet.WIDTH_WINDOW)
            self.buffet.set_no_room(buffet.NO_ROOM_MOVE)
            self.buffet.set_rows(buffet.ROWS_STACKED)
            self.buffet.set_shortcuts(buffet.SHORTCUTS_SHOW)
            self.buffet.set_disabled(disabled)
            self.buffet.set_toggles_stay_open(True)     # it's mostly settings: tick several in one go
            self.buffet_shape = shape
        self.buffet_items = items
        self.buffet.set_tooltips(tooltips)

    def open_menu(self, keyboard=False):
        self.refresh_menu()
        self.buffet.open(keyboard=keyboard)
        return True

    def close_menu(self):
        if self.buffet is not None:
            self.buffet.close()

    def _on_menu_toggled(self, button):
        if button.get_active():
            if self.buffet is None or not self.buffet.is_open:
                self.open_menu()
        else:
            self.close_menu()

    def _on_menu_chosen(self, path, _accel):
        item = self.buffet_items.get(path)
        if item is None:
            return
        if self.buffet is not None and self.buffet.is_open:
            # A setting, with the menu still open: change it now, then show what that changed (choosing GIF
            # greys out Sound)
            item.activate()
            self._sync_open_menu()
        else:
            GLib.idle_add(lambda: item.activate() and False)    # once the menu has closed

    def _sync_open_menu(self):
        """The open menu's ticks, greyed-out items and tooltips, from the Gtk items."""
        active, disabled, tooltips = {}, set(), {}
        for title, menu in self.menu_parts:
            for entry in self._menu_entries(menu, [buffet.plain(title)], {}, disabled, tooltips):
                if entry[0] in ("check", "file"):
                    label = entry[1] if entry[0] == "file" else buffet.plain(entry[1])
                    active[" → ".join([buffet.plain(title), label])] = entry[3]
        self.buffet.set_active(active)
        self.buffet.set_disabled(disabled)
        self.buffet.set_tooltips(tooltips)

    def menu_key(self, event):
        """F10 opens the menu, as it would a menu bar."""
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        if event.keyval == Gdk.KEY_F10 and not mods:
            return self.open_menu(keyboard=True)
        return False
