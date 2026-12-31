"""Recording video from the command line on X11: xl-screenshot --record.

Run as a user would (the launcher, as a separate process). A window in this
test changes from red to blue while it's being recorded, and the video is
decoded to check it saw both."""
import helpers  # noqa: F401  (paths, a temporary home folder, English)
import glob, os, signal, subprocess, sys, time
subprocess.Popen(["openbox"], stderr=subprocess.DEVNULL); time.sleep(1)
import gi
gi.require_version("Gst", "1.0"); gi.require_version("GstPbutils", "1.0")
from gi.repository import Gtk, Gdk, GLib, Gst, GstPbutils
from xlscreenshot import recorder
Gst.init(None)

fails = []
def check(n, c): print(("PASS " if c else "FAIL ") + n); c or fails.append(n)
def settle(t=0.3):
    end = time.time() + t
    while time.time() < end:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(0.01)

OUT = os.path.join(os.environ["HOME"], "out"); os.makedirs(OUT)
LAUNCHER = os.path.join(helpers.BIN, "xl-screenshot")
env = dict(os.environ, NO_AT_BRIDGE="1")
def cmd(*args): return [sys.executable, LAUNCHER, *args]
def run(*args, timeout=60):
    p = subprocess.run(cmd(*args), capture_output=True, env=env, timeout=timeout)
    return p.returncode, p.stdout.decode().strip(), p.stderr.decode()
def start(*args):
    return subprocess.Popen(cmd(*args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
def finish(p, timeout=60):
    """Wait for a recording process while this test's window stays drawn."""
    end = time.time() + timeout
    while p.poll() is None and time.time() < end:
        settle(0.05)
    out, err = p.communicate(timeout=5)
    return p.returncode, out.decode().strip(), err.decode()

def info(path):
    """(width, height, seconds, fps) of a video, or None."""
    try:
        i = GstPbutils.Discoverer.new(10 * Gst.SECOND).discover_uri(Gst.filename_to_uri(path))
        v = i.get_video_streams()[0]
        return v.get_width(), v.get_height(), i.get_duration() / Gst.SECOND, v.get_framerate_num()
    except (GLib.Error, IndexError):
        return None

def frame_colors(path, x, y):
    """The (r, g, b) at x, y in every frame."""
    pipe = Gst.parse_launch(f'filesrc location="{path}" ! decodebin ! videoconvert '
                            f'! video/x-raw,format=RGB ! appsink name=s sync=false emit-signals=false')
    sink = pipe.get_by_name("s")
    pipe.set_state(Gst.State.PLAYING)
    colors = []
    while True:
        sample = sink.emit("try-pull-sample", 5 * Gst.SECOND)
        if sample is None:
            break
        caps = sample.get_caps().get_structure(0)
        w = caps.get_value("width")
        stride = (w * 3 + 3) // 4 * 4
        buf = sample.get_buffer()
        ok, m = buf.map(Gst.MapFlags.READ)
        i = y * stride + x * 3
        colors.append(tuple(m.data[i:i + 3]))
        buf.unmap(m)
    pipe.set_state(Gst.State.NULL)
    return colors

def near(c, want, tol=60): return all(abs(a - b) <= tol for a, b in zip(c, want))

# ---- Options ----
rc, out, err = run("--help")
check("--help has the recording options",
      rc == 0 and all(o in out for o in ("--record", "--duration", "--fps", "--stop")))
for args, says in ((["--duration", "3"], "add --record"),
                   (["--format", "webm"], "add --record"),
                   (["--record", "--annotate"], "--annotate can't be used with --record"),
                   (["--record", "--clipboard"], "--clipboard can't be used with --record"),
                   (["--record", "--format", "png"], "not png"),
                   (["--format", "gif"], "add --record"),
                   (["--record", "--file", "-"], "- can't be used"),
                   (["--record", "--fps", "0"], "from 1 to 60")):
    rc, out, err = run(*args)
    check(f"{' '.join(args)}: refused ({says})", rc == 2 and says in err)
rc, out, err = run("--stop")
check("--stop with nothing recording says so", rc == 1 and "nothing is being recorded" in err)
check("this computer can record WebM", "webm" in recorder.available_formats())

# ---- Something to record: a window that turns from red to blue ----
win = Gtk.Window(title="Record me")
win.set_decorated(False)
win.move(200, 150); win.set_default_size(300, 200)
color = {"now": (1, 0, 0)}
area = Gtk.DrawingArea()
area.connect("draw", lambda w, cr: (cr.set_source_rgb(*color["now"]), cr.paint()))
win.add(area); win.show_all(); settle(1)
def turn_blue():
    color["now"] = (0, 0, 1); area.queue_draw(); return False

# ---- --area, with the color change ----
target = os.path.join(OUT, "area.webm")
p = start("--record", "--area", "201,151,251,151", "--duration", "2.5", target)
GLib.timeout_add(1300, turn_blue)
rc, out, err = finish(p)
v = info(target)
check(f"--area --duration 2.5: saved, path printed ({out})", rc == 0 and out == target and v is not None)
check(f"an odd size becomes even: 251x151 recorded as 250x150 ({v and v[:2]})", v and v[:2] == (250, 150))
check(f"it lasts about 2.5 s at 30 fps ({v and round(v[2], 2)} s, {v and v[3]} fps)",
      v and 2.0 <= v[2] <= 3.2 and v[3] == 30)
colors = frame_colors(target, 100, 75)
check(f"it saw the window red, then blue ({len(colors)} frames)",
      len(colors) > 30 and near(colors[2], (255, 0, 0)) and near(colors[-2], (0, 0, 255)))

# ---- The default place and name ----
color["now"] = (1, 0, 0); area.queue_draw(); settle(0.2)
DEFAULT = recorder.default_format()
ext = recorder.VIDEO_EXT[DEFAULT]
check(f"the default is MP4 where it's installed ({DEFAULT})",
      DEFAULT == ("mp4" if "mp4" in recorder.available_formats() else "webm"))
rc, out, err = run("--record", "--area", "0,0,320,240", "--duration", "1")
videos = os.path.join(os.environ["HOME"], "Videos", "xl-Screenshot")
v = info(out) if rc == 0 else None
check(f"without a file: Videos/xl-Screenshot/Recording-…{ext} ({out.replace(os.environ['HOME'], '~')})",
      rc == 0 and os.path.dirname(out) == videos and os.path.basename(out).startswith("Recording-")
      and out.endswith(ext) and v is not None)
check(f"…at {recorder.default_fps(DEFAULT)} frames a second ({v and v[3]})", v and v[3] == recorder.default_fps(DEFAULT))
rc, out2, err = run("--record", "--area", "0,0,320,240", "--duration", "1", "--file", out)
check("an existing file isn't replaced: a number is added", rc == 0 and out2 == out[:-len(ext)] + "_1" + ext)
rc, out3, err = run("--record", "--area", "0,0,320,240", "--duration", "1", "--overwrite", out)
check("--overwrite replaces it", rc == 0 and out3 == out)
rc, out, err = run("--record", "--area", "0,0,320,240", "--duration", "1", os.path.join(OUT, "size-$wx$h"))
check(f"$w and $h in the name, and {ext} added ({os.path.basename(out)})", out.endswith("size-320x240" + ext))

# ---- Screens, a screen, a window, a frame rate ----
rc, out, err = run("--record", "--screens", "--duration", "1", os.path.join(OUT, "screens.webm"))
v = info(out)
check(f"--screens: the whole desktop ({v and v[:2]})", rc == 0 and v and v[:2] == (1280, 800))
rc, out, err = run("--record", "--screen", "1", "--fps", "15", "--duration", "1.5", os.path.join(OUT, "s1.webm"))
v = info(out)
check(f"--screen 1 --fps 15 ({v and v[:2]}, {v and v[3]} fps)", rc == 0 and v and v[:2] == (1280, 800) and v[3] == 15)
wid = win.get_window().get_xid()
p = start("--record", "--window-id", hex(wid), "--duration", "1", os.path.join(OUT, "window.webm"))
rc, out, err = finish(p)
v = info(out)
check(f"--window-id: the window's size ({v and v[:2]})", rc == 0 and v and v[:2] == (300, 200))
rc, out, err = run("--record", "--area", "1200,700,300,300", "--duration", "1", os.path.join(OUT, "edge.webm"))
v = info(out)
check(f"an area partly off the screen is cut to the screen ({v and v[:2]})", rc == 0 and v and v[:2] == (80, 100))
rc, out, err = run("--record", "--area", "1300,900,50,50", "--duration", "1", os.path.join(OUT, "off.webm"))
check("an area off the screen: an error, no file", rc == 1 and "off the screen" in err
      and not os.path.exists(os.path.join(OUT, "off.webm")))

# ---- Selection: the app's own overlay, drawn here as a user would ----
from xlscreenshot import cli
from xlscreenshot.selection import SelectionOverlay
class E: pass
def ev(x, y): e = E(); e.x, e.y, e.button = x, y, 1; return e
def overlays(): return [t for t in Gtk.Window.list_toplevels() if isinstance(t, SelectionOverlay) and t.get_mapped()]
target = os.path.join(OUT, "selection.webm")
args = cli.build_parser().parse_args(["--record", "--selection", "--duration", "1", target])
cap = cli.Capture(args); cap.start(); settle(1)
ovs = overlays()
check("--record --selection: the Selection overlay comes up", len(ovs) == 1)
if ovs:
    ov = ovs[0]
    ov.on_button_press(None, ev(40, 50)); ov.on_motion_notify(None, ev(240, 150)); ov.on_button_release(None, ev(240, 150)); settle(0.3)
    ov.on_capture_confirmed(None)
end = time.time() + 10
while time.time() < end and not cap.done: settle(0.1)
v = cap.video and info(cap.video)
check(f"…records the area drawn, once the overlay is gone (200x100: {v and v[:2]})",
      cap.video == target and v and v[:2] == (200, 100) and not overlays())
args = cli.build_parser().parse_args(["--record", "--selection", os.path.join(OUT, "sel-esc.webm")])
cap = cli.Capture(args); cap.start(); settle(1)
for ov in overlays(): ov.on_cancel_clicked(None)
end = time.time() + 3
while time.time() < end and not cap.done: settle(0.1)
check("--record --selection, Esc: nothing recorded", cap.done and cap.recorder is None and cap.video is None
      and not os.path.exists(os.path.join(OUT, "sel-esc.webm")))

# ---- MP4 ----
if "mp4" in recorder.available_formats():
    # A whole screen at 60 frames a second, with something moving: no frames
    # skipped (WebM's encoder couldn't keep up, which made the pointer jump)
    from xlscreenshot import recorder as R
    frames = {}
    target = os.path.join(OUT, "smooth.mp4")
    rec = R.Recorder((0, 0, 1280, 800), target, "mp4", on_finished=lambda p, e: frames.update(done=(p, e)))
    # Something moving: this test's window changes color 60 times a second
    tick = {"n": 0, "on": True}
    def animate():
        tick["n"] += 1
        color["now"] = ((tick["n"] * 7 % 256) / 255, (tick["n"] * 13 % 256) / 255, 0.5)
        area.queue_draw()
        return tick["on"]
    GLib.timeout_add(16, animate)
    settle(1); rec.start()
    # The queue in front of the encoder stays nearly empty when it keeps up;
    # one that can't fills it, and then frames are skipped
    backlog, end = 0.0, time.time() + 3
    while time.time() < end:
        settle(0.05)
        backlog = max(backlog, rec.pipeline.get_by_name("q").get_property("current-level-time") / 1e9)
    rec.stop()
    end = time.time() + 20
    while "done" not in frames and time.time() < end: settle(0.1)
    tick["on"] = False
    check(f"MP4, a whole screen at 60 fps: about 60 frames a second grabbed ({rec.frames / 3:.0f}/s), "
          f"and the encoder keeps up (at most {backlog:.2f} s waiting)",
          frames.get("done", (None,))[0] == target and rec.frames / 3 >= 54 and backlog < 0.5)
    rc, out, err = run("--record", "--area", "0,0,640,480", "--duration", "2", "--format", "mp4",
                       os.path.join(OUT, "clip"))
    v = info(out)
    check(f"--format mp4: an .mp4 ({os.path.basename(out)}, {v and v[:2]})",
          rc == 0 and out.endswith("clip.mp4") and v and v[:2] == (640, 480))
    # Recorded into an MKV, then moved into the MP4: the timing must survive
    # (frames stored out of order once made it twice as long)
    check(f"…and lasts as long as it was recorded (2 s: {v and round(v[2], 2)} s)", v and 1.8 <= v[2] <= 2.4)
    check("…with no MKV left behind once it's done", not os.path.exists(os.path.join(OUT, "clip.mkv")))
    rc, out, err = run("--record", "--area", "0,0,320,240", "--duration", "1", os.path.join(OUT, "named.mp4"))
    check("a .mp4 file name means MP4", rc == 0 and out.endswith("named.mp4")
          and open(out, "rb").read(12)[4:8] == b"ftyp")
    # A recording that's cut off (a crash, a power cut): the MKV it was being
    # recorded into plays
    p = start("--record", "--area", "200,150,300,200", os.path.join(OUT, "crash.mp4"))
    settle(3)
    p.kill(); p.wait()
    try: os.unlink(os.path.join(GLib.get_user_runtime_dir(), "xl-screenshot-recording.pid"))
    except OSError: pass
    kept = os.path.join(OUT, "crash.mkv")
    frames_kept = frame_colors(kept, 10, 10) if os.path.exists(kept) else []
    check(f"an MP4 recording that's killed leaves an MKV that plays ({len(frames_kept)} frames)",
          not os.path.exists(os.path.join(OUT, "crash.mp4")) and len(frames_kept) >= 30)
else:
    print("PASS MP4: not installed here (gstreamer1.0-plugins-ugly), so not tried")

# ---- GIF ----
if "gif" in recorder.available_formats():
    color["now"] = (1, 0, 0); area.queue_draw(); settle(0.3)
    target = os.path.join(OUT, "clip.gif")
    p = start("--record", "--area", "200,150,300,200", "--duration", "2", target)
    GLib.timeout_add(1000, turn_blue)
    rc, out, err = finish(p)
    data = open(out, "rb").read() if rc == 0 else b""
    # GStreamer can't read GIFs back; ffmpeg (which made it) can
    probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                            "stream=width,height,nb_read_frames:format=duration", "-of", "default=nw=1", out],
                           capture_output=True, text=True).stdout if rc == 0 else ""
    g = dict(line.split("=", 1) for line in probe.split())
    w, h = int(g.get("width", 0)), int(g.get("height", 0))
    n, secs = int(g.get("nb_read_frames", 0)), float(g.get("duration", 0))
    check(f"a .gif file name makes a GIF ({w}x{h}, {len(data) // 1024} KB)",
          rc == 0 and out == target and data[:6] == b"GIF89a" and (w, h) == (300, 200))
    check(f"…at about 15 frames a second, lasting about 2 s ({n} frames, {secs:.2f} s)",
          secs and 13.5 <= n / secs <= 16.5 and 1.6 <= secs <= 2.5)
    check("…that loops", b"NETSCAPE2.0" in data)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout if rc == 0 else b""
    size = w * h * 3
    frames = [tuple(raw[k + (100 * w + 150) * 3:k + (100 * w + 150) * 3 + 3]) for k in range(0, len(raw), size)] if size else []
    check(f"…and saw the window red, then blue ({len(frames)} frames)",
          len(frames) >= 20 and near(frames[1], (255, 0, 0)) and near(frames[-1], (0, 0, 255)))
    check("…with no MKV left behind", not os.path.exists(os.path.join(OUT, "clip.mkv")))
else:
    print("PASS GIF: ffmpeg isn't installed here, so not tried")

# ---- Stopping: --stop, Ctrl+C, and one at a time ----
target = os.path.join(OUT, "stopped.webm")
p = start("--record", "--area", "0,0,320,240", target)
settle(2)
rc2, out2, err2 = run("--record", "--area", "0,0,320,240", "--duration", "1", os.path.join(OUT, "second.webm"))
check("a second recording is refused while one runs", rc2 == 1 and "already running" in err2)
t = time.time()
rc_stop, _o, _e = run("--stop")
stop_took = time.time() - t
rc, out, err = finish(p)
v = info(target)
check(f"--stop finishes it, and returns once the file is ready ({stop_took:.1f} s)",
      rc_stop == 0 and rc == 0 and out == target and p.returncode == 0 and v is not None
      and stop_took < 5)
check(f"it lasts until it was stopped ({v and round(v[2], 1)} s)", v and 1.4 <= v[2] <= 3.0)
check("the recording's note is gone once it's done", not glob.glob(os.path.join(GLib.get_user_runtime_dir(), "xl-screenshot-recording.pid")))

target = os.path.join(OUT, "ctrl-c.webm")
p = start("--record", "--area", "0,0,320,240", target)
settle(1.5)
p.send_signal(signal.SIGINT)
rc, out, err = finish(p)
check(f"Ctrl+C finishes the video too ({info(target) and round(info(target)[2], 1)} s)",
      rc == 0 and out == target and info(target) is not None)

target = os.path.join(OUT, "delay.webm")
t = time.time()
p = start("--record", "--area", "0,0,320,240", "--delay", "1", "--duration", "1", target)
rc, out, err = finish(p)
v = info(target)
check(f"--delay 1 waits first, then records 1 s ({time.time() - t:.1f} s in all, {v and round(v[2], 1)} s of video)",
      rc == 0 and v and 0.7 <= v[2] <= 1.6 and time.time() - t >= 2)

target = os.path.join(OUT, "canceled.webm")
p = start("--record", "--area", "0,0,320,240", "--delay", "3", target)
settle(1)
p.send_signal(signal.SIGINT)
rc, out, err = finish(p, timeout=10)
check("Ctrl+C during the delay cancels: no video", rc == 1 and "canceled" in err and not os.path.exists(target))

# ---- Sound ----
def streams(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "csv=p=0",
                          path], capture_output=True, text=True).stdout.split()
    return [tuple(reversed(line.split(","))) for line in out]
tones = dict(env, XL_SCREENSHOT_SOUND_SOURCE="audiotestsrc is-live=true wave=sine freq=440",
             XL_SCREENSHOT_MIC_SOURCE="audiotestsrc is-live=true wave=sine freq=1000")
target = os.path.join(OUT, "sound.mp4")
p = subprocess.run(cmd("--record", "--sound", "--mic", "--area", "0,0,320,240", "--duration", "1.5", target),
                   capture_output=True, env=tones, timeout=60)
check("--sound --mic: an MP4 with AAC sound", p.returncode == 0 and streams(target) == [("video", "h264"), ("audio", "aac")])
rc, out, err = run("--record", "--sound", "--area", "0,0,320,240", os.path.join(OUT, "s.gif"))
check("--sound with a GIF: refused, saying why", rc != 0 and "GIFs can't have sound" in err)
rc, out, err = run("--sound", "--area", "0,0,320,240", os.path.join(OUT, "s.png"))
check("--sound without --record: refused", rc != 0 and "add --record" in err)
# No sound server (the real source, here): the picture alone, saying so
target = os.path.join(OUT, "nosound.webm")
rc, out, err = run("--record", "--mic", "--area", "0,0,320,240", "--duration", "1", target)
if recorder._have("pulsesrc"):
    check("no sound server: recorded anyway, without sound, saying so",
          rc == 0 and streams(target) == [("video", "vp8")] and "without sound" in err)
else:   # (GitHub's test computers have no gstreamer1.0-pulseaudio)
    check("no sound support installed: refused, with the apt line",
          rc != 0 and "gstreamer1.0-pulseaudio" in err)

print("FAILURES:", fails or "none")
