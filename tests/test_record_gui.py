"""Recording from xl-Screenshot's window (X11): the Shot/Video switch, the
Video presets in the menu, recording a Screen, Window and Selection, stopping
(the panel icon's action, xl-screenshot --stop), and the window afterwards:
the first frame with a play badge, its length, Open With, Save As, Copy."""
import helpers  # paths, a temporary home folder, English
import os, sys, time, subprocess, signal, json, shutil
# No sound server here: test tones stand in for the computer's sound and the microphone
os.environ["XL_SCREENSHOT_SOUND_SOURCE"] = "audiotestsrc is-live=true wave=sine freq=440"
os.environ["XL_SCREENSHOT_MIC_SOURCE"] = "audiotestsrc is-live=true wave=sine freq=1000"
subprocess.Popen(["openbox"], stderr=subprocess.DEVNULL); time.sleep(1)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, Gio, GdkPixbuf
from xlscreenshot import recorder, config
from xlscreenshot.window import ScreenshotWindow
from xlscreenshot import video_ui
from xlscreenshot.video_ui import video_folder, format_duration, preset_label, HOLD_DIR
TRASH = os.path.join(os.environ["HOME"], ".local/share/Trash/files")
def trashed(path):
    return os.path.exists(os.path.join(TRASH, os.path.basename(path)))

fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n); c or fails.append(n)

def settle(t=0.3):
    end = time.time() + t
    while time.time() < end:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(0.01)

def wait(cond, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if cond(): return True
        settle(0.05)
    return False

def saved():
    with open(config.CONFIG_PATH) as f:
        return json.load(f)

def solid(color):
    """A window of one color, to record."""
    win = Gtk.Window(); win.set_decorated(False); win.move(0, 0); win.resize(1280, 800)
    css = Gtk.CssProvider(); css.load_from_data(f"window {{ background: {color}; }}".encode())
    win.get_style_context().add_provider(css, 800)
    win.show_all(); settle(0.5)
    return win

backdrop = solid("#ff0000")

# ---- The switch and the menu ----
w = ScreenshotWindow(); w.show_all(); settle(0.5)
# As the app does (application.py): --stop sends SIGINT
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda: (w.stop_recording(), True)[1])
check("starts in Shot mode", not w.video_mode() and w.shot_toggle.get_active())
check("no player bar until there's a video", not w.player_bar.get_visible())
check("Video can be chosen on X11 with GStreamer", w.video_toggle.get_sensitive())
check("the Delay box shows its unit ('0 s')", w.delay_spin.get_text() == "0 s")
w.delay_spin.set_value(2); settle()
check("…and a changed delay too ('2 s'), saved as a number",
      w.delay_spin.get_text() == "2 s" and saved()["delay_sec"] == 2)
w.delay_spin.set_value(0); settle()

w.video_toggle.set_active(True); settle()
check("the switch turns Video on and saves it", w.video_mode() and saved()["capture_mode"] == "video")
check("…and the window's title (in the panel's window list) says xl-Screen Recorder", w.get_title() == "xl-Screen Recorder")
w.shot_toggle.set_active(True); settle()
check("…and xl-Screenshot again in Shot mode", w.get_title() == "xl-Screenshot")
w.video_toggle.set_active(True); settle()
check("Window Shadow says it's for Window screenshots", "Window screenshots" in (w.menu_shadow.get_tooltip_text() or ""))
check("Window Shadow isn't greyed out", w.menu_shadow.get_sensitive())
keys = list(w.video_preset_items)
check("four presets in the menu, in order", keys == ["mp4-60", "mp4-30", "webm-30", "gif"])
avail = recorder.available_formats()
check("MP4, 60 fps is the default", w.video_preset_items["mp4-60"].get_active() and w.current_preset() == "mp4-60")
for key, fmt, _fps in recorder.PRESETS:
    item = w.video_preset_items[key]
    check(f"{key}: available here, so it can be picked", item.get_sensitive() == (fmt in avail))
w.video_preset_items["webm-30"].set_active(True); settle()
check("picking a preset saves it", saved()["video_preset"] == "webm-30")
w.video_preset_items["mp4-60"].set_active(True); settle()

# The Buffet menu: every part at once, in two columns
w.menu_button.set_active(True); settle(0.5)
check("the menu button opens the Buffet menu", w.buffet is not None and w.buffet.is_open)
places = {c.title: p for c, p in w.buffet.places.items()}
check("Options and Help on the left; Screenshot, Video and Sound on the right",
      [t for t, p in sorted(places.items(), key=lambda kv: kv[1]) if p[1] == 0] == ["Options", "Help"]
      and [t for t, p in sorted(places.items(), key=lambda kv: kv[1]) if p[1] == 1] == ["Screenshot", "Video", "Sound"])
labels = {" → ".join(i.path) for c in w.buffet.columns for i in c.items}
check("…with all the items", {"Options → Include Pointer", "Options → Fast Selection", "Screenshot → PNG (Lossless)",
                               "Video → GIF, 15 fps (For Sharing)", "Sound → Record Computer Sound",
                               "Sound → Record Microphone", "Help → About"} <= labels)
was = w.menu_pointer.get_active()
w.buffet.close(); w._on_menu_chosen("Options → Include Pointer", None); settle(0.3)
check("choosing an item does what the item does", w.menu_pointer.get_active() != was)
w.menu_pointer.set_active(was); settle()
# Ticks and choices leave it open, so several can be changed in one go
w.menu_button.set_active(True); settle(0.4)
def bitem(path): return next(i for c in w.buffet.columns for i in c.items if " → ".join(i.path) == path)
was = w.menu_pointer.get_active()
w.buffet.activate(bitem("Options → Include Pointer")); settle(0.3)
check("ticking Include Pointer in the menu changes it, and the menu stays open",
      w.menu_pointer.get_active() != was and w.buffet.is_open and bitem("Options → Include Pointer").toggle.active != was)
w.buffet.activate(bitem("Options → Include Pointer")); settle(0.3)
w.buffet.activate(bitem("Video → GIF, 15 fps (For Sharing)")); settle(0.3)
check("choosing GIF: still open, GIF ticked, MP4 unticked",
      w.buffet.is_open and w.current_preset() == "gif" and bitem("Video → GIF, 15 fps (For Sharing)").toggle.active
      and not bitem("Video → MP4, 60 fps (Smoothest)").toggle.active)
check("…and Sound greys out right away, saying why", not bitem("Sound → Record Microphone").enabled
      and "GIF" in (bitem("Sound → Record Microphone").get_tooltip_text() or ""))
w.buffet.activate(bitem("Video → MP4, 60 fps (Smoothest)")); settle(0.3)
check("back to MP4: Sound can be chosen again", bitem("Sound → Record Microphone").enabled)
esc = Gdk.Event.new(Gdk.EventType.KEY_PRESS); esc.keyval = Gdk.KEY_Escape; esc.state = 0
w.buffet.on_key_press(w.buffet.popup, esc); settle()
check("Escape closes it", not w.buffet.is_open and not w.menu_button.get_active())
ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS); ev.keyval = Gdk.KEY_F10; ev.state = 0
w.on_key_press(w, ev); settle(0.3)
check("F10 opens it", w.buffet.is_open)
w.buffet.close(); settle()

# Sound
check("sound is off to start with", not w.menu_sound.get_active() and not w.menu_mic.get_active())
check("…and can be chosen for an MP4", w.menu_sound.get_sensitive() and w.menu_mic.get_sensitive())
w.video_preset_items["gif"].set_active(True); settle()
check("for a GIF it's greyed out, saying why", not w.menu_sound.get_sensitive()
      and "GIFs can't have sound" in (w.menu_mic.get_tooltip_text() or ""))
w.video_preset_items["mp4-60"].set_active(True); settle()
check("…and back for MP4", w.menu_sound.get_sensitive())
w.menu_sound.set_active(True); settle()
check("ticking it saves it", saved()["record_sound"] and not saved()["record_mic"])
w.menu_sound.set_active(False); settle()

w2 = ScreenshotWindow(); settle()
check("a new window remembers Video mode", w2.video_mode() and w2.video_toggle.get_active())
w2.destroy()

# ---- A whole-screen recording, stopped like the panel icon does ----
start_t = time.time()
w.on_screen_capture_clicked(None)
check("the window hides to record", wait(lambda: w.is_recording(), 10) and not w.get_visible())
check("a whole-screen recording has no red frame (there's nowhere outside it)", not w.record_frame.is_shown())
pid_file = os.path.join(GLib.get_user_runtime_dir(), "xl-screenshot-recording.pid")
check("a PID file lets xl-screenshot --stop find the recording", os.path.isfile(pid_file))
settle(1.0)
backdrop.destroy(); backdrop = solid("#0000ff"); settle(1.0)
w.stop_recording()
check("right after Stop, the window shows a spinner while it finishes",
      w.get_visible() and w.finishing_box.get_visible() and w.finishing_spinner.props.active
      and not w.preview_area.get_visible())
settle(0.3)
win = w.get_window()
Gdk.pixbuf_get_from_window(win, 0, 0, win.get_width(), win.get_height()).savev(
    os.path.join(helpers.PICTURES, "record-finishing.png"), "png", [], [])
check("stopping brings the window back with the video", wait(lambda: w.video_path is not None, 30) and w.get_visible())
check("…and the spinner goes", not w.finishing_box.get_visible() and w.player_bar.get_visible())
settle(1.0)
need = w.preview_area.get_size_request()
check("…and the thumbnail has all the room it needs (not cut off at the bottom)",
      w.preview_area.get_allocated_height() >= need.height and w.preview_area.get_allocated_width() >= need.width)
path = w.video_path

check("the video waits, not saved yet, as an MP4", path and os.path.dirname(path) == HOLD_DIR
      and path.endswith(".mp4") and not w.video_saved)
check("…and the line under it says so", "Not saved yet" in w.video_info.get_text())
check("…Videos/xl-Screenshot is left alone until it's saved",
      not os.path.isdir(video_folder()) or not os.listdir(video_folder()))
check("…named Recording-date-time", os.path.basename(path).startswith("Recording-"))
check("no MKV left beside it", not [f for f in os.listdir(HOLD_DIR) if f.endswith(".mkv")])
check("the PID file is gone", not os.path.exists(pid_file))
info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                       "stream=width,height,r_frame_rate:format=duration", "-of", "json", path],
                      capture_output=True, text=True)
probe = json.loads(info.stdout)
st = probe["streams"][0]
print("  ", st, probe["format"])
check("the whole screen, 1280x800", (st["width"], st["height"]) == (1280, 800))
check("at 60 fps", st["r_frame_rate"] == "60/1")
dur = float(probe["format"]["duration"])
check(f"about 2 s long ({dur:.2f})", 1.5 < dur < 3.5)
first = tuple(w.active_pixbuf.get_pixels()[:3]) if w.active_pixbuf is not None else None
check(f"the thumbnail is the first frame (red: {first})", first is not None and
      first[0] > 230 and first[1] < 30 and first[2] < 30)
check("Open With replaces Annotate", w.open_with_btn.get_visible() and not w.annotate_btn.get_visible())
check("the length and size show under it",
      w.video_info.get_visible() and "1280×800" in w.video_info.get_text())
check("Save As and Copy are on", w.save_btn.get_sensitive() and w.copy_btn.get_sensitive())
settle(1.0)        # let the window finish resizing to the thumbnail
win = w.get_window()
shot = Gdk.pixbuf_get_from_window(win, 0, 0, win.get_width(), win.get_height())
shot.savev(os.path.join(helpers.PICTURES, "record-result.png"), "png", [], [])
alloc = w.preview_area.get_allocation()
cx, cy = alloc.x + alloc.width // 2, alloc.y + alloc.height // 2
px = shot.get_pixels()[cy * shot.get_rowstride() + cx * shot.get_n_channels():][:3]
check(f"a play badge in the middle of the thumbnail (white there: {tuple(px)})", px[0] > 200 and px[1] > 200 and px[2] > 200)

# ---- Playing it in the window ----
def frame_color():
    f = w.player_frame()
    if f is None:
        return None
    f.flush()
    data = bytes(f.get_data())
    st = f.get_stride()
    i = (f.get_height() // 2) * st + (f.get_width() // 2) * 4
    b, g, r = data[i], data[i + 1], data[i + 2]           # cairo: BGRx in memory
    return r, g, b
check("a bar for playing it shows under the picture", w.player_bar.get_visible()
      and w.play_scale.get_visible() and w.play_time.get_text().startswith("0:00 / 0:0"))
check("…and the length isn't shown twice", "0:0" not in w.video_info.get_text())
class Click: pass
ev = Click(); ev.button = 1; ev.type = Gdk.EventType.BUTTON_PRESS
w.on_preview_button_press(w.preview_area, ev)
check("a click on the picture plays it", wait(lambda: w.is_playing(), 5))
wait(lambda: w.player.position() > 0.5, 5)
check(f"…it moves along ({w.player.position():.2f} s), and the slider follows",
      w.player.position() > 0.4 and w.play_scale.get_value() > 0.2)
c = frame_color()
check(f"…drawing the video's frames ({c})", c is not None and c[0] > 200 and c[2] < 60)
w.on_preview_button_press(w.preview_area, ev); settle(0.3)
check("another click pauses it", not w.is_playing())
held = w.player.position(); settle(0.5)
check("…and it stays put", abs(w.player.position() - held) < 0.02)
w.play_scale.emit("change-value", Gtk.ScrollType.JUMP, 2.3); settle(0.8)
c = frame_color()
check(f"dragging the slider shows that moment, paused (blue at 2.3 s: {c})", c is not None and c[2] > 200 and c[0] < 60)
key = Gdk.Event.new(Gdk.EventType.KEY_PRESS); key.keyval = Gdk.KEY_space; key.window = w.get_window()
w.set_focus(None)
w.on_key_press(w, key)
check("Space plays it", wait(lambda: w.is_playing(), 5))
check("…to the end, where it stops", wait(lambda: w.player.ended, 10) and wait(lambda: not w.is_playing(), 5))
w.toggle_play()
check("playing again starts over", wait(lambda: w.is_playing(), 5) and w.player.position() < 1.0)
w.toggle_play(); settle(0.2)

# Open With: the apps for the type, then Show in Folder
desk = os.path.join(os.environ["HOME"], ".local/share/applications")
os.makedirs(desk, exist_ok=True)
from gi.repository import GdkPixbuf
big = os.path.join(os.environ["HOME"], "big.png")
GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 256, 256).savev(big, "png", [], [])
fake_apps = {
    "xl-test-player": ("Test Player", "video/mp4;", ""),
    "org.example.TestPlayer": ("Test Player", "video/mp4;", ""),       # a Flatpak copy
    "xl-test-editor": ("Big Icon Editor", "video/mp4;", f"Icon={big}\n"),
    "xl-test-hidden": ("Hidden Helper", "video/mp4;", "NoDisplay=true\n"),
    "xl-test-anyfile": ("Any File Tool", "application/octet-stream;", ""),
    "io.github.xlcheese.XlAnnotate": ("xl-Annotate", "video/mp4;", ""),
}
cache = "[MIME Cache]\n"
by_type = {}
for app_id, (name, mime, extra) in fake_apps.items():
    with open(os.path.join(desk, app_id + ".desktop"), "w") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec=true %f\nMimeType={mime}\n{extra}")
    by_type.setdefault(mime.rstrip(";"), []).append(app_id + ".desktop")
# What update-desktop-database writes (not every computer has it)
with open(os.path.join(desk, "mimeinfo.cache"), "w") as f:
    f.write("[MIME Cache]\n" + "".join(f"{t}={';'.join(ids)};\n" for t, ids in by_type.items()))
settle(0.5)
w._build_open_with_menu()
labels = []
for item in w.open_with_menu.get_children():
    if isinstance(item, Gtk.SeparatorMenuItem):
        labels.append("—"); continue
    child = item.get_child()
    if isinstance(child, Gtk.Box):
        labels.append([c for c in child.get_children() if isinstance(c, Gtk.Label)][0].get_text())
    else:
        labels.append(item.get_label())
print("   Open With:", labels)
check("Open With lists an installed video app", "Test Player" in labels)
check("…but no Show in Folder while it isn't saved", "Show in Folder" not in labels)
check("…each app once (a Flatpak and a system copy look alike)", labels.count("Test Player") == 1)
check("…not apps hidden from menus", "Hidden Helper" not in labels)
check("…not apps that take any file", "Any File Tool" not in labels)
check("…not xl-Annotate (it can't play videos)", "xl-Annotate" not in labels)
sizes = []
for item in w.open_with_menu.get_children():
    child = item.get_child()
    if isinstance(child, Gtk.Box):
        img = child.get_children()[0]
        sizes.append(img.get_pixel_size())
check(f"…with menu-sized icons, even an app whose icon is a big picture ({sizes})",
      "Big Icon Editor" in labels and sizes and all(sz == 16 for sz in sizes))

# Copy puts the file on the clipboard, for pasting in Nemo or a chat
w.copy_video(); settle()
cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
uris = cb.wait_for_uris()
check("Copy offers the file", uris == [Gio.File.new_for_path(path).get_uri()])
gnome = cb.wait_for_contents(Gdk.Atom.intern("x-special/gnome-copied-files", False))
check("…as a file Nemo can paste", gnome is not None and gnome.get_data().decode().startswith("copy\n"))

# Save As moves it
target = os.path.join(os.environ["HOME"], "clip")
w.move_video(target + ".mp4")
check("Save As moves the video", os.path.isfile(target + ".mp4") and not os.path.exists(path)
      and w.video_path == target + ".mp4")
check("…and the line under it shows its name", "clip.mp4" in w.video_info.get_text()
      and "Not saved" not in w.video_info.get_text() and w.video_saved)
w._build_open_with_menu()
check("…and Open With now offers Show in Folder", w.open_with_menu.get_children()[-1].get_label() == "Show in Folder")

# A screenshot afterwards is a picture again
w.shot_toggle.set_active(True); settle()
w.toggle_play(); wait(lambda: w.is_playing(), 5)
w.on_screen_capture_clicked(None)
check("starting a capture stops the video playing", w.player is None)
check("in Shot mode, Screen takes a picture again", wait(lambda: w.get_visible() and w.video_path is None, 10)
      and w.annotate_btn.get_visible() and not w.open_with_btn.get_visible() and not w.video_info.get_visible())
check("…replacing a saved video quietly (no notice), keeping the file",
      not w.notice_box.get_visible() and os.path.isfile(target + ".mp4"))
w.video_toggle.set_active(True); settle()

# ---- Window: just that window ----
target_win = Gtk.Window(title="record me"); target_win.move(200, 150); target_win.resize(321, 201)
target_win.show_all(); settle(0.8)
w.video_preset_items["webm-30"].set_active(True); settle()
w.menu_sound.set_active(True); w.menu_mic.set_active(True); settle()
xid = target_win.get_window().get_xid()
from xlscreenshot.capture import window_capture_rect
rect = window_capture_rect(hex(xid))
w._begin_capture(); settle()
w.perform_window_grab(hex(xid))
check("Window: recording", wait(lambda: w.is_recording(), 10))
settle(1.0)
w.stop_recording()
check("a WebM shows the spinner too", w.finishing_box.get_visible())
check("…WebM finishes", wait(lambda: w.video_path is not None, 20) and w.video_path.endswith(".webm"))
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=width,height", "-of", "json", w.video_path],
                                 capture_output=True, text=True).stdout)["streams"][0]
print("   window rect", rect, "video", info)
check("…the size of the window, made even", (info["width"], info["height"]) ==
      (rect[2] - rect[2] % 2, rect[3] - rect[3] % 2))
target_win.destroy()
streams = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
                                     "-of", "json", w.video_path], capture_output=True, text=True).stdout)["streams"]
check("…with sound (Opus), one track", [(st["codec_type"], st["codec_name"]) for st in streams]
      == [("video", "vp8"), ("audio", "opus")])
def loudness(path, filt):
    out = subprocess.run(["ffmpeg", "-i", path, "-af", f"{filt},{filt},volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return float(out.split("mean_volume:")[1].split()[0])
check("…both the computer's sound and the microphone, mixed",
      loudness(w.video_path, "lowpass=f=600") > -20 and loudness(w.video_path, "highpass=f=800") > -20)
w.toggle_play()
check("…and it plays in the window to the end", wait(lambda: not w.is_playing(), 15))
w.menu_sound.set_active(False); w.menu_mic.set_active(False); settle()

webm = w.video_path

# ---- Selection, as a GIF, stopped with xl-screenshot --stop ----
if "gif" in avail:
    w.video_preset_items["gif"].set_active(True); settle()
    w._begin_capture(); settle()
    w.record_rect((100, 100, 301, 151))
    check("Selection as GIF: recording", wait(lambda: w.is_recording(), 10))
    settle(1.0)
    stopper = subprocess.Popen([sys.executable, os.path.join(helpers.BIN, "xl-screenshot"), "--stop"],
                               env=dict(os.environ, PYTHONPATH=helpers.LIB))
    t0 = time.time()
    ok = wait(lambda: w.video_path is not None and w.video_path.endswith(".gif"), 40)
    print(f"   after --stop ({time.time() - t0:.1f} s):", w.video_path, w.recorder, stopper.poll())
    check("xl-screenshot --stop stops a recording made in the window",
          wait(lambda: w.video_path is not None, 40) and w.video_path.endswith(".gif"))
    check("…and --stop returns", wait(lambda: stopper.poll() is not None, 10) and stopper.returncode == 0)
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height",
                                      "-of", "json", w.video_path], capture_output=True, text=True).stdout)["streams"][0]
    check("…300x150 (odd sizes made even)", (info["width"], info["height"]) == (300, 150))
    check("the GIF's first frame is the thumbnail", w.active_pixbuf.get_width() == 300)

    # The unsaved WebM was replaced: a notice offers to save it
    check("replacing an unsaved recording shows a notice", w.notice_box.get_visible()
          and "Trash" in w.notice_label.get_text() and w.notice_button.get_label() == "Save It")
    check("…and holds the file meanwhile", os.path.isfile(webm) and not trashed(webm))
    w.notice_button.clicked(); settle()
    saved_webm = os.path.join(video_folder(), os.path.basename(webm))
    check("Save It saves it in Videos/xl-Screenshot", os.path.isfile(saved_webm) and not os.path.exists(webm))
    check("…and says where", "Videos/xl-Screenshot" in w.notice_label.get_text())

# ---- Stop and Discard ----
w.video_preset_items["mp4-30"].set_active(True); settle()
before = set(os.listdir(HOLD_DIR))
w.on_screen_capture_clicked(None)
check("Discard: recording", wait(lambda: w.is_recording(), 10))
settle(0.5)
w.cancel_recording(); settle(1.0)
check("Stop and Discard keeps nothing", set(os.listdir(HOLD_DIR)) == before)
check("…and the window comes back", w.get_visible() and not w.is_recording())
check("…the PID file is gone", not os.path.exists(pid_file))

# ---- Closing to the tray: an unsaved video goes straight to the Trash ----
shown = w.video_path
w.clear_capture(); settle()
check("clearing forgets the video", w.video_path is None and not w.open_with_btn.get_visible())
if shown:
    check("…and an unsaved one goes to the Trash", trashed(shown) and not os.path.exists(shown))

# ---- Replaced, and no Save It: to the Trash when the notice ends ----
def held_copy(name):
    p = os.path.join(HOLD_DIR, name)
    shutil.copyfile(target + ".mp4", p)
    return p
video_ui.NOTICE_SECONDS = 1
first = held_copy("first.mp4")
w.show_video(first); settle()
w.show_video(held_copy("second.mp4")); settle()
check("the replaced one waits while the notice shows", os.path.isfile(first) and w.notice_box.get_visible())
check("…then goes to the Trash", wait(lambda: trashed(first), 5) and not os.path.exists(first)
      and not w.notice_box.get_visible())

# ---- On the clipboard: it waits until something else is copied ----
copied = w.video_path
w.copy_video(); settle()
w.show_video(held_copy("third.mp4")); settle(2.0)
check("a replaced recording that's on the clipboard isn't trashed", os.path.isfile(copied)
      and Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_uris() == [Gio.File.new_for_path(copied).get_uri()])
Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text("something else", -1); settle(0.5)
check("…until something else is copied: then to the Trash", trashed(copied) and not os.path.exists(copied))

# ---- Quitting with Keep Unsaved Capture (on to start with): it's there next time ----
check("Keep Unsaved Capture is on to start with", w.menu_keep.get_active() and saved().get("keep_unsaved", True))
last = w.video_path
w._video_at_exit()
check("quitting keeps the unsaved recording", os.path.exists(last) and not trashed(last))
w6 = ScreenshotWindow(); w6.show_all(); settle(1.0)
check("…and the next start shows it, with no 'Recovered' note", w6.video_path == last and not w6.notice_box.get_visible())
w6._video_at_exit(); w6.destroy(); settle()
# A screenshot too, as a picture
w.clear_video(notice=False); settle()
pic = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 64, 48); pic.fill(0x00ff00ff)
w.update_screenshot_buffer(pic); settle()
w._video_at_exit()
check("quitting keeps an unsaved screenshot", os.path.exists(video_ui.HELD_SHOT))
w7 = ScreenshotWindow(); w7.show_all(); settle(1.0)
check("…and the next start shows it", w7.active_pixbuf is not None and w7.video_path is None
      and w7.active_pixbuf.get_width() == 64 and w7.annotate_btn.get_visible())
w7.shot_saved = True; w7._video_at_exit(); w7.destroy(); settle()
check("…but not once it's been saved", not os.path.exists(video_ui.HELD_SHOT))
w.clear_capture(); settle()
# Closing to the tray keeps it in the window
w.update_screenshot_buffer(pic); settle()
w.get_application = lambda: type("App", (), {"tray": object()})()
w.on_delete_event(w, None); settle()
check("closing to the tray keeps an unsaved capture", w.active_pixbuf is not None)
del w.get_application
w.show_all(); w.clear_capture(); settle()

# ---- Without it: quitting puts the unsaved one in the Trash ----
w.menu_keep.set_active(False); settle()
check("turning it off saves that", saved()["keep_unsaved"] is False)
w.show_video(held_copy("quit.mp4")); settle()
last = w.video_path
w._video_at_exit()
check("quitting puts the unsaved recording in the Trash", trashed(last) and not os.path.exists(last))
w.clear_video(notice=False)

# ---- After a crash: the next start shows what was left ----
left = held_copy("left-behind.mp4")
w4 = ScreenshotWindow(); w4.show_all(); settle(1.0)
check("a recording left by a crash comes back at the next start", w4.video_path == left and not w4.video_saved)
check("…saying so", w4.notice_box.get_visible() and "Recovered" in w4.notice_label.get_text())
w4.clear_video(notice=False); w4.destroy(); settle()
# Cut off while making the MP4 from its MKV: the MKV is the one to keep
shutil.copyfile(target + ".mp4", os.path.join(HOLD_DIR, "cut.mkv"))
open(os.path.join(HOLD_DIR, "cut.mp4"), "wb").write(b"half an mp4")
w5 = ScreenshotWindow(); w5.show_all(); settle(1.0)
check("…the MKV, when the MP4 wasn't finished", w5.video_path == os.path.join(HOLD_DIR, "cut.mkv")
      and not os.path.exists(os.path.join(HOLD_DIR, "cut.mp4")))
w5.clear_video(notice=False); w5.destroy(); settle()

# ---- Without GStreamer's plugins: presets greyed out with the apt line ----
real = recorder.available_formats
recorder.available_formats = lambda: {"webm"}
w3 = ScreenshotWindow(); settle()
check("without MP4 support the MP4 presets are greyed out",
      not w3.video_preset_items["mp4-60"].get_sensitive() and not w3.video_preset_items["mp4-30"].get_sensitive())
check("…saying what to install", "gstreamer1.0-plugins-ugly" in (w3.video_preset_items["mp4-60"].get_tooltip_text() or ""))
check("…and WebM is used instead", w3.current_preset() == "webm-30")
recorder.available_formats = real
w3.destroy()

# ---- A wide screenshot, then a tall recording: the thumbnail's new size was set while it was hidden
# (behind the spinner), and the window kept the screenshot's height, cutting the video's thumbnail off ----
w7 = ScreenshotWindow(); w7.present(); settle()
w7.video_toggle.set_active(True); settle()
w7.update_screenshot_buffer(GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 1200, 600)); settle(0.5)
w7._begin_capture(); settle(0.5)
w7.start_recording((100, 50, 500, 720)); settle(1.5)
edges = sorted(tuple(e.get_position()) + tuple(e.get_size()) for e in w7.record_frame.edges)
check("recording an area: a 1px red frame just outside it, on all four sides (no compositor: no shadow)",
      edges == sorted([(98, 48, 504, 1), (98, 771, 504, 1), (98, 49, 1, 722), (601, 49, 1, 722)]))
root = Gdk.get_default_root_window()
shot = Gdk.pixbuf_get_from_window(root, 95, 45, 510, 730)
def rgb(pb, x, y):
    o = y * pb.get_rowstride() + x * pb.get_n_channels(); return tuple(pb.get_pixels()[o:o + 3])
check("…drawn red on the screen", rgb(shot, 3, 300)[0] > 200 and rgb(shot, 3, 300)[1] < 100)
from Xlib import display as xdisplay
from Xlib.ext import shape as xshape
xd = xdisplay.Display()
def input_rects(edge):
    return xd.create_resource_object("window", edge.get_window().get_xid()).shape_get_rectangles(xshape.SK.Input).rectangles
check("…and clicks go through it (no input area)", all(input_rects(e) == [] for e in w7.record_frame.edges))
w7.menu_frame.set_active(False); settle(0.3)
check("Show Recording Frame off: it goes at once, and that's saved", not w7.record_frame.is_shown()
      and saved()["record_frame"] is False)
w7.menu_frame.set_active(True); settle(0.3)
check("…on again: back", w7.record_frame.is_shown())
w7.stop_recording()
check("Stop takes the frame away", not w7.record_frame.is_shown())
check("a tall recording after a wide screenshot: shown", wait(lambda: w7.video_path is not None, 30))
settle(1.0)
frame0 = recorder.probe(w7.video_path)[0]
check("the frame isn't in the video (it's outside the area)", frame0 is not None
      and all(rgb(frame0, x, y)[0] < 200 or rgb(frame0, x, y)[1] > 100 for x, y in ((0, 0), (0, 300), (499, 300), (250, 719))))
check("…with its thumbnail's full height, not the screenshot's", w7.preview_area.get_size_request().height == 302
      and w7.preview_area.get_preferred_height()[0] == 302 and w7.preview_area.get_allocated_height() >= 302)
# Cinnamon can leave it behind the window that was recorded: a moment "always on top" brings it in front
other = Gtk.Window(title="in front"); other.set_default_size(700, 800); other.show_all(); settle(0.5)
def stacking():
    out = subprocess.run(["xprop", "-root", "_NET_CLIENT_LIST_STACKING"], capture_output=True, text=True).stdout
    return [int(x, 16) for x in out.split("#")[-1].replace(",", " ").split()] if "#" in out else []
def in_front():
    ids = stacking(); a, b = w7.get_window().get_xid(), other.get_window().get_xid()
    return a in ids and b in ids and ids.index(a) > ids.index(b)
w7.get_window().lower(); other.present(); settle(0.5)
behind = not in_front()
w7._make_sure_in_front(); settle(0.6)
check("left behind another window, it's brought in front", behind and in_front())
check("…and isn't left always on top", not (w7.get_window().get_state() & Gdk.WindowState.ABOVE))
other.destroy()
w7.clear_video(notice=False); w7.destroy(); settle()

print("FAILURES:", fails or "none")
