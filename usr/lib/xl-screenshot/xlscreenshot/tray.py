"""The optional system tray icon, and starting xl-Screenshot at login.

Turned on with "Show in System Tray" in xl-Screenshot's menu. While it's on:
clicking the icon starts a Selection capture, right-clicking it shows a
menu, closing the window only hides it, and xl-Screenshot starts at login
(with just the tray icon).
"""

import os
import shutil

import gi
from gi.repository import GLib, Gtk

from xlshared.ui import ICONS_DIR
from xlshared.i18n import _
from .config import APP_ID, APP_NAME, APP_FALLBACK_ICON

try:
    gi.require_version("XApp", "1.0")
    from gi.repository import XApp       # Mint's tray icons (Cinnamon's tray applet)
    HAS_XAPP = True
except (ValueError, ImportError):
    HAS_XAPP = False

# The icon: our Selection icon redrawn on the 16px grid tray icons use,
# since a click starts a Selection. Cinnamon's tray only recolors icons
# (dark on a light panel, light on a dark one) when it finds them by name:
# given as a file, an icon shows up black, or not at all.
TRAY_ICON = "xl-screenshot-tray-symbolic"
TRAY_FALLBACK_ICON = "applets-screenshooter-symbolic"

AUTOSTART_DIR = os.path.join(GLib.get_user_config_dir(), "autostart")
AUTOSTART_PATH = os.path.join(AUTOSTART_DIR, f"{APP_ID}.desktop")

_USER_HICOLOR = os.path.join(GLib.get_user_data_dir(), "icons", "hicolor")


def _same_file_contents(a, b):
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def tray_icon_name(name=TRAY_ICON, fallback=TRAY_FALLBACK_ICON):
    """Make sure Cinnamon can find one of our tray icons by name, and return
    the name (or fallback).

    Once installed (the .deb) the icon is in /usr/share/icons already. When
    running from the unpacked folder, it's copied into ~/.local/share/icons,
    where Cinnamon also looks."""
    if os.path.isfile(f"/usr/share/icons/hicolor/scalable/actions/{name}.svg"):
        return name
    ours = os.path.join(ICONS_DIR, "hicolor", "scalable", "actions", f"{name}.svg")
    user = os.path.join(_USER_HICOLOR, "scalable", "actions", f"{name}.svg")
    if not os.path.isfile(ours):
        return fallback
    if not _same_file_contents(ours, user):
        try:
            os.makedirs(os.path.dirname(user), exist_ok=True)
            shutil.copyfile(ours, user)
            # Touch the theme folder so Cinnamon notices the new icon
            os.utime(_USER_HICOLOR, None)
        except OSError as e:
            print(f"Could not install the tray icon: {e}")
            return fallback
    return name


class TrayIcon:
    """The icon in the panel's tray. `window` is the ScreenshotWindow."""

    def __init__(self, window, on_quit):
        self.window = window
        self.on_quit = on_quit
        self.icon = XApp.StatusIcon()
        self.icon.set_name(APP_ID)
        self.icon.set_icon_name(tray_icon_name())
        self.icon.set_tooltip_text(APP_NAME + "\n" + _("Click for a Selection capture"))
        self.menu = self._build_menu()
        self.icon.set_secondary_menu(self.menu)      # right-click
        self.icon.connect("activate", self.on_activate)
        self.icon.set_visible(True)
        self.on_stop = None         # while recording: what a click does (stop)

    def begin_recording(self, menu, on_stop):
        """While recording, this same icon is the recording light (see video_ui): its picture, tooltip,
        menu and click change, so the panel never has a gap where one icon went and the next came."""
        self.on_stop = on_stop
        self.icon.set_secondary_menu(menu)

    def end_recording(self):
        self.on_stop = None
        self.icon.set_icon_name(tray_icon_name())
        self.icon.set_tooltip_text(APP_NAME + "\n" + _("Click for a Selection capture"))
        self.icon.set_secondary_menu(self.menu)

    def _build_menu(self):
        menu = Gtk.Menu()

        def item(label, handler):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda _mi: handler())
            menu.append(mi)
            return mi

        # Translators: {name} is the program name, xl-Screenshot
        item(_("Show {name}").format(name=APP_NAME), self.window.show_from_tray)
        menu.append(Gtk.SeparatorMenuItem())
        self.screens_item = item(_("Screens"), lambda: self.window.tray_capture("screens"))
        item(_("Screen"), lambda: self.window.tray_capture("screen"))
        item(_("Window"), lambda: self.window.tray_capture("window"))
        item(_("Selection"), lambda: self.window.tray_capture("selection"))
        menu.append(Gtk.SeparatorMenuItem())
        item(_("Quit"), self.on_quit)
        menu.show_all()
        self.show_screens(getattr(self.window, "multi_monitor", False))
        return menu

    def show_screens(self, multi):
        """Offer Screens only with more than one monitor."""
        self.screens_item.set_visible(multi)

    def on_activate(self, icon, button, time):
        # Left click: straight into a Selection capture (or, while recording, stop)
        if button == 1:
            if self.on_stop is not None:
                self.on_stop()
            else:
                self.window.tray_capture("selection")

    def destroy(self):
        if self.icon is not None:
            self.icon.set_visible(False)
            self.icon = None


# ---- Start at login ----

def _desktop_quote(text):
    """Quote a path for a .desktop Exec line (handles spaces and quotes)."""
    for ch in ("\\", '"', "`", "$"):
        text = text.replace(ch, "\\" + ch)
    return f'"{text}"'


def set_autostart(enabled, command):
    """Add or remove the login entry. command: how to start xl-Screenshot
    (the plain command once installed, or this folder's launcher)."""
    if not enabled:
        try:
            os.remove(AUTOSTART_PATH)
        except FileNotFoundError:
            pass
        except OSError as e:
            print(f"Could not remove {AUTOSTART_PATH}: {e}")
        return
    exec_cmd = command if command == "xl-screenshot" else _desktop_quote(command)
    text = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=" + _("Keep xl-Screenshot in the system tray") + "\n"
        f"Exec={exec_cmd} --tray\n"
        f"Icon={APP_FALLBACK_ICON}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    try:
        os.makedirs(AUTOSTART_DIR, exist_ok=True)
        with open(AUTOSTART_PATH, "w") as f:
            f.write(text)
    except OSError as e:
        print(f"Could not write {AUTOSTART_PATH}: {e}")
