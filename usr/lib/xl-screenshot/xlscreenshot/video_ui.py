"""The video side of the main window: the Shot/Video switch, the Video part of
the menu, recording (with a stop icon in the panel), and the window after a
recording (its first frame, Open With, Save As, Copy).

A mixin for ScreenshotWindow. Recording goes through the same capture code as
pictures: in Video mode each capture hands its rectangle to start_recording
instead of taking a picture of it (see record_rect in window.py).
"""

import atexit
import os
import shutil
import time

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from xlshared.i18n import _
from xlshared.ui import themed_icon_name, confirm_overwrite
from . import recorder
from .config import save_config
from .tray import HAS_XAPP, tray_icon_name

if HAS_XAPP:
    from gi.repository import XApp

SHOT_ICON = ("xl-screenshot-shot-symbolic", "camera-photo-symbolic")
VIDEO_ICON = ("xl-screenshot-video-symbolic", "camera-video-symbolic")
# The tray while recording: a red LED blinking between lit and dim. Symbolic, so
# the panel draws it at the tray icon's size (a full-color icon gets the panel's
# colored-icon size, and the icons beside it shift), in the theme's red and orange
RECORDING_ICONS = ("xl-screenshot-recording-symbolic", "xl-screenshot-recording-dim-symbolic")
RECORDING_FALLBACK = "media-record"
BLINK_MS = 700
# Our own apps: xl-Annotate opens a GIF or a video's still, but can't play it
OUR_APP_IDS = ("io.github.xlcheese.",)
FOLDER_NAME = "xl-Screenshot"
THUMB_W, THUMB_H = 408, 300     # the default thumbnail's largest size (as in window.py)
# A recording waits here until it's saved, like a screenshot waits in the
# window: on disk, so a crash doesn't lose it (the next start shows it again)
HOLD_DIR = os.path.join(GLib.get_user_cache_dir(), "xl-screenshot", "recordings")
VIDEO_EXTS = (".mp4", ".webm", ".gif", ".mkv")
# An unsaved screenshot, kept here from closing to the next start (Keep Unsaved Capture)
HELD_SHOT = os.path.join(GLib.get_user_cache_dir(), "xl-screenshot", "unsaved-screenshot.png")
# How long "The last recording wasn't saved… Save It" stays before the
# recording goes to the Trash
NOTICE_SECONDS = 10


def preset_label(key):
    return {
        "mp4-60": _("MP4, 60 fps (Smoothest)"),
        "mp4-30": _("MP4, 30 fps (Smaller Files)"),
        "webm-30": _("WebM, 30 fps"),
        "gif": _("GIF, 15 fps (For Sharing)"),
    }[key]


def video_folder():
    videos = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_VIDEOS) or \
        os.path.join(os.path.expanduser("~"), "Videos")
    return os.path.join(videos, FOLDER_NAME)


def trash(path):
    """Move a file to the Trash (where it can still be found). If there's
    no Trash for it, it stays put, and is offered again at the next start."""
    try:
        Gio.File.new_for_path(path).trash(None)
        return True
    except GLib.Error as e:
        print(f"Could not move {path} to the Trash: {e.message}")
        return False


def held_recordings():
    """Recordings left waiting (by a crash, or a power cut), newest first. A
    video that was being made from an MKV when it stopped is incomplete: the
    MKV is the one to keep."""
    try:
        names = os.listdir(HOLD_DIR)
    except OSError:
        return []
    paths = [os.path.join(HOLD_DIR, n) for n in names if n.lower().endswith(VIDEO_EXTS)]
    stems = {os.path.splitext(p)[0] for p in paths if p.lower().endswith(".mkv")}
    for p in list(paths):
        if not p.lower().endswith(".mkv") and os.path.splitext(p)[0] in stems:
            trash(p)
            paths.remove(p)
    return sorted(paths, key=lambda p: os.path.getmtime(p), reverse=True)


def format_duration(seconds):
    seconds = int(round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def format_size(nbytes):
    if nbytes >= 1024 * 1024:
        return _("{n:.1f} MB").format(n=nbytes / (1024 * 1024))
    return _("{n} KB").format(n=max(1, nbytes // 1024))


class VideoMixin:
    """Video for ScreenshotWindow. Needs: config, include_pointer, wayland,
    _capturing, restore_window(), _show_error(), _show_pixbuf(), and the
    widgets made in window.py."""

    # ---- Set up (called from ScreenshotWindow.__init__) ----

    def _init_video(self):
        from .record_frame import RecordingFrame
        self.record_frame = RecordingFrame()
        self.capture_mode = self.config["capture_mode"]
        self.recorder = None
        self.video_path = None          # the last recording, once it's finished
        self.video_saved = False        # False while it waits in HOLD_DIR
        self.video_seconds = 0.0
        self._copied_video = None       # the recording on the clipboard
        self._let_go = []               # replaced, but on the clipboard: trashed later
        self._pending_trash = None      # replaced just now: trashed after the notice
        self._notice_timer = None
        self.player = None              # playing the recording in the window (player.py)
        self._player_tick = None
        self._draw_size = (2, 2)
        self._player_size = None
        self._recording_icon = None
        self._recording_tick = None
        self._blink = None
        self._blink_on = True
        self._tray_was_visible = False
        self._clip_widget = None
        self._video_why_not = self._why_no_video()
        if self._video_why_not:
            self.capture_mode = "shot"
        self.shot_saved = False         # the screenshot shown has been saved (since its last change)
        atexit.register(self._video_at_exit)

    def _why_no_video(self):
        """Why recording isn't possible here, or None."""
        if self.wayland:
            return _("Recording video on Cinnamon Wayland isn't possible yet: Linux Mint plans "
                     "it for Mint 28. It works in an X11 session.")
        if not recorder.can_record_x11():
            return _("Recording needs GStreamer: {command}").format(command=recorder.missing_help())
        return None

    def video_mode(self):
        return self.capture_mode == "video" and not self._video_why_not

    def can_record(self):
        return not self._video_why_not

    def _build_mode_switch(self):
        """Two flat buttons, a camera for pictures and a video camera for video: the chosen one shows
        pressed in, as header bar toggle buttons do in Mint-Y. (Not a linked pair: in Mint-Y's header bar
        those don't join up.)"""
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.shot_toggle = Gtk.RadioButton()
        self.video_toggle = Gtk.RadioButton.new_from_widget(self.shot_toggle)
        for button, icon, tip in ((self.shot_toggle, SHOT_ICON, _("Screenshot")),
                                  (self.video_toggle, VIDEO_ICON, _("Video"))):
            button.set_mode(False)          # a button, not a radio circle
            button.set_relief(Gtk.ReliefStyle.NONE)     # flat, in every theme
            button.set_image(Gtk.Image.new_from_icon_name(themed_icon_name(*icon), Gtk.IconSize.BUTTON))
            button.set_tooltip_text(tip)
            box.pack_start(button, False, False, 0)
        if self._video_why_not:
            self.video_toggle.set_sensitive(False)
            self.video_toggle.set_tooltip_text(self._video_why_not)
        (self.video_toggle if self.capture_mode == "video" else self.shot_toggle).set_active(True)
        self.video_toggle.connect("toggled", self.on_mode_toggled)
        self._update_title()
        box.set_valign(Gtk.Align.CENTER)
        return box

    def on_mode_toggled(self, button):
        self.capture_mode = "video" if self.video_toggle.get_active() else "shot"
        self.config["capture_mode"] = self.capture_mode
        save_config(self.config)
        self._update_title()

    def _update_title(self):
        """In the panel's window list: xl-Screenshot, or xl-Screen Recorder in Video mode."""
        from .config import APP_NAME, RECORDER_NAME
        self.set_title(RECORDER_NAME if self.video_mode() else APP_NAME)

    def current_preset(self):
        key = self.config["video_preset"] or recorder.default_preset()
        fmt = recorder.preset(key)[0]
        return key if fmt in recorder.available_formats() else recorder.default_preset()

    def _add_video_menu(self, menu):
        """The Video part of the menu: what recordings are made as."""
        available = recorder.available_formats()
        chosen = self.current_preset()
        self.video_preset_items = {}
        group = None
        for key, fmt, _fps in recorder.PRESETS:
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, preset_label(key))
            group = group or item
            if fmt not in available:
                item.set_sensitive(False)
                item.set_tooltip_text(_("Not installed: {command}").format(command=recorder.missing_help(fmt)))
            self.video_preset_items[key] = item
            menu.append(item)
        self.video_preset_items[chosen].set_active(True)
        for key, item in self.video_preset_items.items():
            item.connect("toggled", self.on_video_preset_toggled, key)
        if self._video_why_not:
            for item in self.video_preset_items.values():
                item.set_sensitive(False)
        menu.append(Gtk.SeparatorMenuItem())
        self.menu_frame = Gtk.CheckMenuItem(label=_("Show Recording Frame"))
        self.menu_frame.set_active(self.config["record_frame"])
        self.menu_frame.set_tooltip_text(_("While recording a Selection or a Window, a thin red line around "
                                           "it, just outside, so it isn't in the video"))
        self.menu_frame.connect("toggled", self.on_frame_toggled)
        if self._video_why_not:
            self.menu_frame.set_sensitive(False)
        menu.append(self.menu_frame)

    def on_frame_toggled(self, item):
        self.config["record_frame"] = item.get_active()
        save_config(self.config)
        if self.is_recording():
            if item.get_active():
                self._show_record_frame()
            else:
                self.record_frame.hide()

    def _show_record_frame(self):
        if self.recorder is not None and self.config["record_frame"]:
            self.record_frame.show(self.recorder.rect, Gdk.get_default_root_window().get_scale_factor())

    def _add_sound_menu(self, menu):
        """The Sound part of the menu: the computer's sound, the microphone, or both."""
        self.menu_sound = Gtk.CheckMenuItem(label=_("Record Computer Sound"))
        self.menu_mic = Gtk.CheckMenuItem(label=_("Record Microphone"))
        self.menu_sound.set_active(self.config["record_sound"])
        self.menu_mic.set_active(self.config["record_mic"])
        self.menu_sound.connect("toggled", self.on_sound_toggled, "record_sound")
        self.menu_mic.connect("toggled", self.on_sound_toggled, "record_mic")
        menu.append(self.menu_sound)
        menu.append(self.menu_mic)
        self._update_sound_menu()

    def _update_sound_menu(self):
        """Greyed out, saying why, for GIFs (they have no sound) or when sound can't be recorded here."""
        fmt = recorder.preset(self.current_preset())[0]
        if self._video_why_not:
            why = self._video_why_not
        elif fmt == "gif":
            why = _("GIFs can't have sound")
        elif not recorder.can_record_sound(fmt):
            why = _("Not installed: {command}").format(command=recorder.sound_missing_help(fmt))
        else:
            why = None
        tips = (_("What the computer plays, such as a video or the apps' sounds"),
                _("Your voice, from the microphone chosen in Sound settings"))
        for item, tip in zip((self.menu_sound, self.menu_mic), tips):
            item.set_sensitive(why is None)
            item.set_tooltip_text(why or tip)

    def sounds_wanted(self):
        """(computer sound, microphone) for the next recording."""
        if not self.menu_sound.get_sensitive():
            return False, False
        return self.menu_sound.get_active(), self.menu_mic.get_active()

    def on_sound_toggled(self, item, key):
        self.config[key] = item.get_active()
        save_config(self.config)

    def on_video_preset_toggled(self, item, key):
        if item.get_active():
            self.config["video_preset"] = key
            save_config(self.config)
            self._update_sound_menu()

    # ---- Recording ----

    def start_recording(self, rect):
        """Called, after the delay, with the rectangle to record (real pixels)."""
        root = Gdk.get_default_root_window()
        scale = root.get_scale_factor()
        rect = recorder.even_rect(rect, (root.get_width() * scale, root.get_height() * scale))
        if rect is None:
            self.restore_window()
            return
        fmt, fps = recorder.preset(self.current_preset())
        folder = HOLD_DIR
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            self._show_error(_("Could not record"), str(e))
            self.restore_window()
            return
        # Translators: the start of a recorded video's file name (the date and time follow)
        name = _("Recording") + time.strftime("-%Y-%m-%d_%H-%M-%S") + recorder.VIDEO_EXT[fmt]
        path = recorder.unused(os.path.join(folder, name))
        sound, mic = self.sounds_wanted()
        self.recorder = recorder.Recorder(rect, path, fmt, fps=fps, pointer=self.include_pointer,
                                          sound=sound, mic=mic, on_finished=self._recording_finished)
        try:
            self.recorder.start()
        except RuntimeError as e:
            self.recorder = None
            self._show_error(_("Could not record"), str(e))
            self.restore_window()
            return
        if not self.recorder.recording:
            return              # it failed at once; _recording_finished has said why
        from .cli import write_pid_file
        write_pid_file()        # so xl-screenshot --stop can stop it
        self._show_recording_icon()
        self._show_record_frame()

    def is_recording(self):
        return self.recorder is not None and self.recorder.recording

    def stop_recording(self):
        """Stop (the panel icon, xl-screenshot --stop, Ctrl+C in a terminal)."""
        if not self.is_recording():
            return
        self.recorder.stop()
        self.record_frame.hide()
        if self._recording_icon is not None:
            self._recording_icon.set_tooltip_text(_("Finishing the video…"))
            self._recording_icon.set_icon_name(self._led_names[0])     # steady while it finishes
        if self.recorder.finishing:
            # Finishing the video, then loading it, takes a moment: show the
            # window meanwhile, saying so
            self._show_finishing()

    def cancel_recording(self):
        """Stop and throw the recording away."""
        if self.recorder is not None:
            rec = self.recorder
            rec.on_finished = None
            rec.cancel()
            self.recorder = None
            self._recording_done_cleanup()
            self._hide_finishing()
            self.restore_window()

    def _recording_done_cleanup(self):
        from .cli import remove_pid_file
        remove_pid_file()
        self.record_frame.hide()
        self._hide_recording_icon()

    def _recording_finished(self, path, error):
        rec, self.recorder = self.recorder, None
        self._recording_done_cleanup()
        if path is None:
            self._hide_finishing()
            self._show_error(_("The recording failed"), error or "")
            self.restore_window()
            return
        self.video_seconds = rec.elapsed() if rec is not None else 0.0
        self.show_video(path)
        if error:
            self._show_error(_("The recording was kept as an MKV file"), error)
        elif rec is not None and rec.sound_error:
            self.show_notice(_("Recorded without sound: {error}").format(error=rec.sound_error))

    def _show_finishing(self):
        """From Stop until the video shows: a spinner where it will be."""
        self.preview_area.hide()
        self.video_info.hide()
        self.player_bar.hide()
        self.notice_box.hide()
        self.annotate_btn.hide()
        self.open_with_btn.hide()
        self.save_btn.set_sensitive(False)
        self.copy_btn.set_sensitive(False)
        self.finishing_label.set_text(_("Making the GIF…") if self.recorder.fmt == "gif"
                                      else _("Finishing the video…"))
        # About the size the thumbnail, its player bar and its info line will be, so the window
        # hardly needs to change size when the video shows (a window that has just come back can miss
        # being asked to grow, which cut off the bottom of the thumbnail)
        _x, _y, w, h = self.recorder.rect
        scale = min(1.0, THUMB_W / max(w, 1), THUMB_H / max(h, 1))
        below = (self.player_bar.get_preferred_height()[1] + self.video_info.get_preferred_height()[1]
                 + 2 * self.main_box.get_spacing())
        self.finishing_box.set_size_request(max(160, round(w * scale)), max(120, round(h * scale)) + below)
        self._max_size_hint = None
        self.set_geometry_hints(None, None, 0)
        self.resize(1, 1)
        self.finishing_box.show()
        self.finishing_spinner.start()
        self.bring_to_front()

    def _hide_finishing(self):
        self.finishing_spinner.stop()
        self.finishing_box.hide()

    # ---- The panel icon while recording ----

    def _show_recording_icon(self):
        app = self.get_application()
        # The recorder's tray icon becomes the light if it's shown (the screenshot one is left alone), or
        # else the screenshot one
        tray = None
        if app is not None:
            tray = getattr(app, "video_tray", None) or getattr(app, "tray", None)
        self._led_tray = tray
        if HAS_XAPP:
            self._led_names = tuple(tray_icon_name(n, RECORDING_FALLBACK) for n in RECORDING_ICONS)
            menu = Gtk.Menu()
            stop = Gtk.MenuItem(label=_("Stop Recording"))
            stop.connect("activate", lambda *a: self.stop_recording())
            discard = Gtk.MenuItem(label=_("Stop and Discard"))
            discard.connect("activate", lambda *a: self.cancel_recording())
            menu.append(stop)
            menu.append(discard)
            menu.show_all()
            if tray is not None and tray.icon is not None:
                # The tray icon itself becomes the light: no gap in the panel (see TrayIcon.begin_recording())
                icon = tray.icon
                tray.begin_recording(menu, self.stop_recording)
                self._tray_was_visible = True
                icon.set_icon_name(self._led_names[0])
            else:
                icon = XApp.StatusIcon()
                icon.set_name("xl-screenshot-recording")
                icon.set_icon_name(self._led_names[0])
                icon.connect("activate", lambda *a: self.stop_recording())
                icon.set_secondary_menu(menu)
                icon.set_visible(True)
            self._recording_icon = icon
            self._recording_menu = menu
            if self._led_names[1] != RECORDING_FALLBACK:
                self._blink_on = True
                self._blink = GLib.timeout_add(BLINK_MS, self._blink_led)
        self._update_recording_icon()
        self._recording_tick = GLib.timeout_add(1000, self._update_recording_icon)

    def _blink_led(self):
        if self._recording_icon is None or not self.is_recording():
            self._blink = None
            return False
        self._blink_on = not self._blink_on
        self._recording_icon.set_icon_name(self._led_names[0 if self._blink_on else 1])
        return True

    def _update_recording_icon(self):
        if not self.is_recording():
            self._recording_tick = None
            return False
        text = _("Recording {time}. Click to stop.").format(time=format_duration(self.recorder.elapsed()))
        if self._recording_icon is not None:
            # In the tooltip only: a label beside the icon would widen the tray
            self._recording_icon.set_tooltip_text(text)
        return True

    def _hide_recording_icon(self):
        if self._recording_tick is not None:
            GLib.source_remove(self._recording_tick)
            self._recording_tick = None
        if self._blink is not None:
            GLib.source_remove(self._blink)
            self._blink = None
        tray = getattr(self, "_led_tray", None)
        self._led_tray = None
        if self._tray_was_visible:
            # The tray icon was the light: back to itself, in place
            self._tray_was_visible = False
            if tray is not None and tray.icon is not None:
                tray.end_recording()
        elif self._recording_icon is not None:
            self._recording_icon.set_visible(False)
        self._recording_icon = None

    # ---- After recording: the window shows the video ----

    def show_video(self, path, recovered=False, notice=True):
        """Show a recording in the window, waiting to be saved."""
        self.clear_video()
        frame, seconds = recorder.probe(path)
        if recovered and path.lower().endswith(".mkv"):
            self.video_seconds = None       # cut off, so it doesn't know its own length
        elif seconds:
            self.video_seconds = seconds    # the file's own length, when it says
        elif recovered:
            self.video_seconds = None
        self.video_path = path
        self.video_saved = False
        self.base_pixbuf = None
        self.shapes = []
        self.annotate_btn.hide()
        self.open_with_btn.show()
        if frame is None:
            frame = Gtk.IconTheme.get_default().load_icon(themed_icon_name(*VIDEO_ICON), 96, 0)
        self._hide_finishing()
        self._show_pixbuf(frame)
        self._update_video_info()
        self.video_info.show()
        self._reset_player_bar()
        if recovered:
            if notice:
                self.show_notice(_("Recovered from last time: this recording wasn't saved."))
        else:
            self.restore_window()
        for ms in (250, 800):
            GLib.timeout_add(ms, self._fit_window)

    def _fit_window(self):
        """If the window missed being asked to grow (it's smaller than what it holds), ask again."""
        if self.get_visible() and self.active_pixbuf is not None:
            needed = self.get_preferred_size()[0]
            if (self.get_allocated_height() < needed.height or self.get_allocated_width() < needed.width):
                self._max_size_hint = None
                self.set_geometry_hints(None, None, 0)
                self.resize(1, 1)
        return False

    def keeping_unsaved(self):
        """Keep Unsaved Capture: what wasn't saved is still there next time. (Not for the command line.)"""
        return self.keeps_captures and self.config["keep_unsaved"]

    def recover_recording(self):
        """At start: what was left unsaved last time comes back. With Keep Unsaved Capture, a recording
        or a screenshot, as it was; without it, only a recording left by a crash, saying so."""
        if self.video_path is not None or self.active_pixbuf is not None or self.recorder is not None:
            return False
        held = held_recordings()
        shot = HELD_SHOT if os.path.exists(HELD_SHOT) else None
        keep = self.keeping_unsaved()
        if held:
            self.show_video(held[0], recovered=True, notice=not keep)
        elif shot and keep:
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file(shot)
            except GLib.Error:
                pixbuf = None
            if pixbuf is not None:
                # (Any marks are part of the picture now)
                self.base_pixbuf = pixbuf
                self.shapes = []
                self.annotate_btn.show()
                self.open_with_btn.hide()
                self._show_pixbuf(pixbuf)
        if shot:
            try:
                os.unlink(shot)     # it's in the window now; closing keeps it again
            except OSError:
                pass
        return False

    def _update_video_info(self):
        try:
            size = format_size(os.path.getsize(self.video_path))
        except OSError:
            size = ""
        w, h = self.active_pixbuf.get_width(), self.active_pixbuf.get_height()
        # (A video's length is in the bar above; a GIF's isn't known)
        length = ""
        if self.video_saved:
            parts = [length, f"{w}×{h}", size, os.path.basename(self.video_path)]
        else:
            parts = [length, f"{w}×{h}", size, _("Not saved yet")]
        self.video_info.set_text("  ·  ".join(p for p in parts if p))
        self.video_info.set_tooltip_text(self.video_path if self.video_saved else
                                         _("Use Save As to keep it. Otherwise it goes to the Trash "
                                           "when it's replaced or xl-Screenshot closes."))

    def clear_video(self, notice=True):
        """Let go of the recording shown (a new capture replaces it, or the
        window is closed). Unless it was saved, it goes to the Trash: after a
        notice offering to save it, when there's a window to show one in.
        One that's on the clipboard waits, so pasting it still works."""
        self.stop_player()
        path, saved = self.video_path, self.video_saved
        self.video_path = None
        self.video_saved = False
        self.open_with_btn.hide()
        self.video_info.hide()
        self.player_bar.hide()
        if path is None or saved or not os.path.exists(path):
            return
        if path == self._copied_video:
            self._let_go.append(path)
        elif notice:
            self._finish_pending()
            self._pending_trash = path
            self.show_notice(_("The last recording wasn't saved, so it's going to the Trash."),
                             _("Save It"), self.save_pending)
        else:
            trash(path)

    # ---- The line under the thumbnail: "…going to the Trash. Save It" ----

    def show_notice(self, text, button=None, action=None, seconds=None):
        self.notice_label.set_text(text)
        if self._notice_handler is not None:
            self.notice_button.disconnect(self._notice_handler)
            self._notice_handler = None
        if button:
            self.notice_button.set_label(button)
            self._notice_handler = self.notice_button.connect("clicked", lambda _b: action())
            self.notice_button.show()
        else:
            self.notice_button.hide()
        self.notice_box.show()
        if self._notice_timer is not None:
            GLib.source_remove(self._notice_timer)
        self._notice_timer = GLib.timeout_add(int((seconds or NOTICE_SECONDS) * 1000),
                                              self._notice_timed_out)

    def _notice_timed_out(self):
        self._notice_timer = None
        self.notice_box.hide()
        self._finish_pending()
        return False

    def _finish_pending(self):
        """The replaced recording's time is up: to the Trash."""
        path, self._pending_trash = self._pending_trash, None
        if path is not None and os.path.exists(path):
            trash(path)

    def save_pending(self):
        """Save It: the replaced recording goes to Videos/xl-Screenshot after all."""
        path, self._pending_trash = self._pending_trash, None
        if path is None or not os.path.exists(path):
            return
        folder = self.config["last_video_dir"] or video_folder()
        try:
            os.makedirs(folder, exist_ok=True)
            target = recorder.unused(os.path.join(folder, os.path.basename(path)))
            shutil.move(path, target)
        except OSError as e:
            self._show_error(_("Could not save the video"), str(e))
            return
        print(f"File saved to: {target}")
        self.show_notice(_("Saved as {name}").format(name=target.replace(os.path.expanduser("~"), "~", 1)),
                         seconds=5)

    def _video_at_exit(self):
        """Quitting: unsaved recordings go to the Trash (a crash leaves them
        for the next start instead). No widgets here: at exit they may be gone."""
        if self.player is not None:
            self.player.stop()
            self.player = None
        self._finish_pending()
        keep = self.keeping_unsaved()
        if self.video_path and not self.video_saved and os.path.exists(self.video_path) and not keep:
            trash(self.video_path)
        if keep and self.video_path is None and self.active_pixbuf is not None and not self.shot_saved:
            try:
                os.makedirs(os.path.dirname(HELD_SHOT), exist_ok=True)
                self.active_pixbuf.savev(HELD_SHOT, "png", [], [])
            except (GLib.Error, OSError) as e:
                print(f"Could not keep the screenshot: {e}")
        for path in self._let_go:
            if os.path.exists(path):
                trash(path)
        self._let_go = []

    # ---- Playing it in the window (player.py) ----

    def _build_player_bar(self):
        """Under the picture: play/pause, where it's at, and its length."""
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.play_btn = Gtk.Button()
        self.play_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.play_btn.set_focus_on_click(False)
        self.play_btn.connect("clicked", lambda _b: self.toggle_play())
        self.play_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.01)
        self.play_scale.set_draw_value(False)
        self.play_scale.set_hexpand(True)
        self.play_scale.connect("change-value", self.on_scale_moved)
        self.play_time = Gtk.Label()
        self.play_time.get_style_context().add_class("dim-label")
        bar.pack_start(self.play_btn, False, False, 0)
        bar.pack_start(self.play_scale, True, True, 0)
        bar.pack_start(self.play_time, False, False, 0)
        bar.show_all()          # what's inside it...
        bar.hide()              # ...but the bar only once there's a video
        bar.set_no_show_all(True)
        self.player_bar = bar
        self._set_play_icon(False)
        return bar

    def _set_play_icon(self, playing):
        name = "media-playback-pause-symbolic" if playing else "media-playback-start-symbolic"
        self.play_btn.set_image(Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON))
        self.play_btn.set_tooltip_text(_("Pause (Space)") if playing else _("Play (Space)"))

    def _reset_player_bar(self):
        """A new recording shown: the bar at its start. (A GIF just loops:
        no slider or time for it.)"""
        timeline = not self.video_path.lower().endswith(".gif")
        self.play_scale.set_range(0, max(self.video_seconds or 0, 0.01))
        self.play_scale.set_value(0)
        self.play_scale.set_visible(timeline)
        self.play_time.set_visible(timeline)
        self._update_play_time(0)
        self._set_play_icon(False)
        self.player_bar.show()

    def _update_play_time(self, position):
        length = self.video_seconds
        self.play_time.set_text(format_duration(position) +
                                (" / " + format_duration(length) if length else ""))

    def _ensure_player(self):
        if self.player is None and self.video_path:
            from .player import player_for
            try:
                self.player = player_for(self.video_path, self._draw_size,
                                         self.preview_area.queue_draw, self._on_play_end)
            except Exception as e:      # a file it can't read, say
                print(f"Could not play the video: {e}")
                self.player = None
                return None
            self._player_size = self._draw_size
            if self.player.duration:
                self.play_scale.set_range(0, self.player.duration)
        return self.player

    def player_frame(self):
        """What to draw in place of the first frame while playing, or None."""
        if self.player is None:
            return None
        if self._draw_size != self._player_size:
            self._player_size = self._draw_size
            self.player.set_size(*self._draw_size)  # the window was resized
        return self.player.frame()

    def is_playing(self):
        return self.player is not None and self.player.is_playing()

    def toggle_play(self):
        if self.is_playing():
            self.player.pause()
        else:
            if self._ensure_player() is None:
                return self.open_video()        # can't play it here: the default app
            self.player.play()
            if self._player_tick is None:
                self._player_tick = GLib.timeout_add(100, self._on_player_tick)
        self._set_play_icon(self.is_playing())
        self.preview_area.queue_draw()

    def _on_player_tick(self):
        if self.player is None:
            self._player_tick = None
            return False
        if self.player.has_timeline:
            pos = self.player.position()
            self.play_scale.set_value(pos)
            self._update_play_time(pos)
        playing = self.player.is_playing()
        self._set_play_icon(playing)
        if not playing:
            self._player_tick = None
            self.preview_area.queue_draw()      # the play button comes back
            return False
        return True

    def on_scale_moved(self, scale, scroll, value):
        """Dragging the slider moves through the video, playing or paused."""
        if self._ensure_player() is None:
            return False
        lo, hi = scale.get_adjustment().get_lower(), scale.get_adjustment().get_upper()
        value = min(max(value, lo), hi)
        self.player.seek(value)
        self._update_play_time(value)
        return False

    def _on_play_end(self):
        if self.video_seconds:
            self.play_scale.set_value(self.play_scale.get_adjustment().get_upper())
            self._update_play_time(self.video_seconds)
        self._set_play_icon(False)
        self.preview_area.queue_draw()

    def stop_player(self):
        if self.player is not None:
            self.player.stop()
            self.player = None
        if self._player_tick is not None:
            GLib.source_remove(self._player_tick)
            self._player_tick = None
        if hasattr(self, "play_btn"):
            self._set_play_icon(False)

    def video_mime(self):
        return Gio.content_type_guess(self.video_path, None)[0] or "video/mp4"

    def open_video(self, app_info=None):
        """Play the video (the default app, or the one chosen in Open With)."""
        if not self.video_path or not os.path.exists(self.video_path):
            return
        try:
            if app_info is None:
                Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(self.video_path).get_uri(), None)
            else:
                app_info.launch([Gio.File.new_for_path(self.video_path)], None)
        except GLib.Error as e:
            self._show_error(_("Could not open the video"), e.message)

    def _build_open_with_menu(self, *_args):
        """Filled each time it opens: the apps that open this kind of video,
        the default first, and the folder it's in."""
        menu = self.open_with_menu
        for child in menu.get_children():
            menu.remove(child)
        if not self.video_path:
            return
        apps = self.video_apps()
        for app in apps:
            item = Gtk.MenuItem()
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            icon = app.get_icon()
            image = Gtk.Image.new_from_gicon(icon, Gtk.IconSize.MENU) if icon else Gtk.Image()
            image.set_pixel_size(16)        # some apps' icons are big pictures, not themed icons
            box.pack_start(image, False, False, 0)
            box.pack_start(Gtk.Label(label=app.get_display_name(), xalign=0), True, True, 0)
            item.add(box)
            item.connect("activate", lambda _i, a=app: self.open_video(a))
            menu.append(item)
        if not apps:
            none = Gtk.MenuItem(label=_("No app for this kind of video"))
            none.set_sensitive(False)
            menu.append(none)
        if self.video_saved:
            menu.append(Gtk.SeparatorMenuItem())
            folder = Gtk.MenuItem(label=_("Show in Folder"))
            folder.connect("activate", lambda _i: self.show_in_folder())
            menu.append(folder)
        menu.show_all()

    def video_apps(self):
        """The apps to offer in Open With: the default first, then those that
        name this type themselves (not ones that take any image or any file),
        each once (a Flatpak and a system copy of the same app look alike),
        never apps hidden from the menu, nor our own."""
        mime = self.video_mime()
        default = Gio.AppInfo.get_default_for_type(mime, False)
        candidates = ([default] if default is not None else []) + Gio.AppInfo.get_recommended_for_type(mime)
        apps, names = [], set()
        for app in candidates:
            name = app.get_display_name()
            if (not app.should_show() or name in names
                    or (app.get_id() or "").startswith(OUR_APP_IDS)):
                continue
            names.add(name)
            apps.append(app)
        return apps

    def show_in_folder(self):
        """The file manager, with the video selected (or just its folder)."""
        uri = Gio.File.new_for_path(self.video_path).get_uri()
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call_sync("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                          "org.freedesktop.FileManager1", "ShowItems",
                          GLib.Variant("(ass)", ([uri], "")), None, Gio.DBusCallFlags.NONE, 3000, None)
        except GLib.Error:
            folder = Gio.File.new_for_path(os.path.dirname(self.video_path)).get_uri()
            try:
                Gio.AppInfo.launch_default_for_uri(folder, None)
            except GLib.Error as e:
                self._show_error(_("Could not open the folder"), e.message)

    def save_video_as(self):
        """Save As for a recording: it waits on disk already, so saving moves
        it (to Videos/xl-Screenshot, unless you pick somewhere else)."""
        ext = os.path.splitext(self.video_path)[1]
        dialog = Gtk.FileChooserDialog(title=_("Save Video As"), parent=self,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons(_("_Cancel"), Gtk.ResponseType.CANCEL, _("_Save"), Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        dialog.set_do_overwrite_confirmation(False)
        folder = self.config["last_video_dir"] or video_folder()
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass
        if os.path.isdir(folder):
            dialog.set_current_folder(folder)
        dialog.set_current_name(os.path.basename(self.video_path))
        while dialog.run() == Gtk.ResponseType.ACCEPT:
            target = dialog.get_filename()
            if not target:
                continue
            # The video is what it is: keep its own extension
            if os.path.splitext(target)[1].lower() != ext.lower():
                target += ext
            if os.path.abspath(target) == os.path.abspath(self.video_path):
                self.video_saved = True
                self._update_video_info()
                break
            if os.path.exists(target) and not confirm_overwrite(dialog, target):
                continue
            try:
                self.move_video(target)
            except OSError as e:
                self._show_error(_("Could not save the video"), str(e))
                continue
            self.config["last_video_dir"] = os.path.dirname(target)
            save_config(self.config)
            break
        dialog.destroy()

    def move_video(self, target):
        """Save the recording shown as target (moving it there)."""
        shutil.move(self.video_path, target)
        if self._copied_video == self.video_path:
            self._copied_video = target     # pasting finds it where it went
        self.video_path = target
        self.video_saved = True
        print(f"File saved to: {target}")
        self._update_video_info()

    def copy_video(self):
        """Copy the video file, to paste in the file manager or a chat."""
        if self._clip_widget is None:
            self._clip_widget = Gtk.Invisible()
            self._clip_widget.connect("selection-get", self._on_clipboard_get)
            self._clip_widget.connect("selection-clear-event", self._on_clipboard_lost)
        clipboard = Gdk.SELECTION_CLIPBOARD
        widget = self._clip_widget
        Gtk.selection_clear_targets(widget, clipboard)
        for info, target in enumerate(("x-special/gnome-copied-files", "text/uri-list",
                                       "UTF8_STRING", "text/plain")):
            Gtk.selection_add_target(widget, clipboard, Gdk.Atom.intern(target, False), info)
        Gtk.selection_owner_set(widget, clipboard, Gtk.get_current_event_time())
        self._copied_video = self.video_path

    def _on_clipboard_lost(self, *_args):
        """Something else was copied: a replaced recording that was waiting
        only for a paste goes to the Trash now."""
        copied, self._copied_video = self._copied_video, None
        if copied in self._let_go:
            self._let_go.remove(copied)
            if os.path.exists(copied):
                trash(copied)
        return False

    def _on_clipboard_get(self, widget, data, info, time_):
        path = self._copied_video
        if not path:
            return
        uri = Gio.File.new_for_path(path).get_uri()
        target = data.get_target().name()
        if target == "x-special/gnome-copied-files":
            data.set(data.get_target(), 8, f"copy\n{uri}".encode())
        elif target == "text/uri-list":
            data.set_uris([uri])
        else:
            data.set_text(path, -1)
