"""Starting xl-Screenshot: one running copy, and the command-line options."""

import os
import sys

from gi.repository import Gtk, Gio, GLib

from xlshared.ui import add_icon_search_path
from xlshared.i18n import _
from .config import APP_ID, APP_NAME, APP_COMMAND, APP_VERSION
from .window import ScreenshotWindow
from .tray import HAS_XAPP, TrayIcon, set_autostart


def launcher_command():
    """How to start xl-Screenshot again (for the login entry): the plain
    command once installed, or this folder's launcher when run from it."""
    path = os.path.realpath(sys.argv[0])
    if os.path.basename(path) == APP_COMMAND and not path.startswith("/usr/"):
        return path
    return APP_COMMAND


class ScreenshotApp(Gtk.Application):
    """Only one xl-Screenshot runs at a time. Starting it again (from the
    menu, a keyboard shortcut or, later, the tray icon) talks to the copy
    that is already running instead of opening a second window."""

    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.tray = None            # the screenshot tray icon
        self.video_tray = None      # the recorder's tray icon
        self.command = launcher_command()
        self.add_main_option("selection", ord("s"), GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _("Start a Selection capture right away"), None)
        self.add_main_option("tray", ord("t"), GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _("Start with just the tray icon (used when logging in)"), None)
        self.add_main_option("version", ord("v"), GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _("Show the version and quit"), None)

    def do_handle_local_options(self, options):
        if options.contains("version"):
            print(f"{APP_NAME} {APP_VERSION}")
            return 0          # done; don't start the app
        return -1             # carry on as normal

    def do_startup(self):
        Gtk.Application.do_startup(self)
        add_icon_search_path()
        # xl-screenshot --stop (and Ctrl+C in a terminal) stop a recording;
        # otherwise they quit, as they always did
        import signal
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self._on_signal)

    def _on_signal(self):
        if self.window is not None and self.window.recorder is not None:
            self.window.stop_recording()      # (does nothing while it's finishing)
        else:
            self.quit()
        return True

    def do_command_line(self, command_line):
        """Runs in the first copy, for its own start and every later start."""
        options = command_line.get_options_dict().end().unpack()

        first_start = self.window is None
        if first_start:
            self.window = ScreenshotWindow(application=self)
            if self.window.config["show_tray"]:
                self.set_tray(True)
            if self.window.config["show_video_tray"] and self.window.can_record():
                self.set_video_tray(True)

        if not first_start and self.window.recorder is not None:
            self.window.stop_recording()    # starting it again stops a recording
        elif options.get("tray") and self.any_tray():
            if first_start:
                return 0                  # at login: just the tray icon
            self.window.show_from_tray()
        elif self.window.is_busy():
            self.window.present_current()   # capturing or annotating already
        elif options.get("selection"):
            self.window.start_selection()
        else:
            self.window.present()
            if first_start:
                # Let the window appear first, then ask (only ever once)
                GLib.timeout_add(400, self.window.offer_tray_once)
        return 0

    # ---- System tray ----

    def any_tray(self):
        return self.tray is not None or self.video_tray is not None

    def set_tray(self, enabled, mode="shot"):
        """Show or remove a tray icon (the screenshot one, or mode "video" the recorder's), and start (or
        not) at login: while either is shown."""
        attr = "tray" if mode == "shot" else "video_tray"
        icon = getattr(self, attr)
        if enabled and HAS_XAPP:
            if icon is None:
                setattr(self, attr, TrayIcon(self.window, self.quit_from_tray, mode))
        elif icon is not None:
            icon.destroy()
            setattr(self, attr, None)
        set_autostart(self.any_tray(), self.command)

    def set_video_tray(self, enabled):
        self.set_tray(enabled, "video")

    def tray_icons(self):
        return [t for t in (self.tray, self.video_tray) if t is not None]

    def quit_from_tray(self):
        """Quit for real (closing the window only hides it while the tray is on)."""
        w = self.window
        aw = w.annotate_window
        if aw is not None:
            # Ask about unsaved annotations now (close() would only ask later)
            if aw.confirm_discard():
                aw.modified = False
                aw.destroy()                # Discard (or nothing to keep)
            elif w.annotate_window is not None:
                return                      # Cancel: keep everything open
            # (Keep: the annotations went to the screenshot and Annotate closed)
        w.cancel_delay()
        for icon in self.tray_icons():
            icon.destroy()
        self.tray = self.video_tray = None
        self.quit()


def main():
    GLib.set_prgname(APP_COMMAND)
    GLib.set_application_name(APP_NAME)
    from . import cli
    if cli.wants_cli(sys.argv):
        # A command-line capture (or --help): no window, no single-copy check
        return cli.run(sys.argv)
    return ScreenshotApp().run(sys.argv)
