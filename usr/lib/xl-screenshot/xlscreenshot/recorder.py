"""Recording the screen to a video file, with GStreamer.

    recorder = Recorder((x, y, w, h), "/path/clip.mp4", "mp4",
                        fps=60, pointer=True, on_finished=done)
    recorder.start()
    ...
    recorder.stop()        # done(path, None) once the file is complete, or done(path or None, error)

On X11 the picture comes from the desktop itself (ximagesrc), cropped to the
rectangle, which is in real pixels. The rest of the chain (frame rate,
encoding, the file) doesn't care where the picture comes from, so a Wayland
source can be added here once Linux Mint offers one.

WebM is written as it's recorded: a WebM that's cut off (a crash, a power
cut) still plays. An MP4 that's cut off doesn't, so MP4 is recorded into an
MKV next to it (which survives being cut off), and when recording stops the
video is moved into the MP4 without encoding it again, which takes a moment.
GIFs are recorded the same way, then made from the MKV by ffmpeg, with a
palette made for that clip. If finishing fails, the MKV is kept.

Sound (MP4 and WebM): the computer's sound (what the speakers play: the
default output's "monitor"), the microphone (the default input), or both
mixed into one track, from PulseAudio or PipeWire's stand-in for it. It's
recorded in the same pipeline as the picture, on the same clock, so the two
stay in step. AAC in an MP4, Opus in a WebM. GIFs have no sound.

GStreamer is imported only when recording, so the app still starts without it.
"""

import os
import shutil

FORMATS = ("mp4", "webm", "gif")           # every format that can be asked for
VIDEO_EXT = {"webm": ".webm", "mp4": ".mp4", "gif": ".gif"}
EXT_TO_VIDEO = {".webm": "webm", ".mp4": "mp4", ".m4v": "mp4", ".gif": "gif"}
GIF_FPS = 15

# The choices in the app's menu: (key, format, frames a second)
PRESETS = (("mp4-60", "mp4", 60), ("mp4-30", "mp4", 30), ("webm-30", "webm", 30), ("gif", "gif", GIF_FPS))
PRESET_KEYS = tuple(p[0] for p in PRESETS)

_gst = None


def gst():
    """GStreamer, started on first use; None if it isn't installed."""
    global _gst
    if _gst is None:
        try:
            import gi
            gi.require_version("Gst", "1.0")
            from gi.repository import Gst
            Gst.init(None)
            _gst = Gst
        except (ImportError, ValueError):
            _gst = False
    return _gst or None


def _have(*elements):
    Gst = gst()
    return Gst is not None and all(Gst.ElementFactory.find(e) for e in elements)


def _h264_encoder():
    """x264enc (gstreamer1.0-plugins-ugly), or openh264enc with h264parse."""
    if _have("x264enc"):
        return "x264enc"
    if _have("openh264enc", "h264parse"):
        return "openh264enc"
    return None


def _aac_encoder():
    """An AAC encoder: fdkaacenc, avenc_aac (gstreamer1.0-libav) or voaacenc."""
    return next((e for e in ("fdkaacenc", "avenc_aac", "voaacenc") if _have(e)), None)


def _audio_encoder(fmt):
    if fmt == "webm":
        return "opusenc bitrate=128000" if _have("opusenc") else None
    if fmt == "mp4":
        aac = _aac_encoder()
        return f"{aac} bitrate=160000" if aac else None
    return None


# Where the sound comes from (see SOUND_SOURCE_ENV)
SOUND_SOURCES = {"sound": "pulsesrc device=@DEFAULT_MONITOR@ provide-clock=false",
                 "mic": "pulsesrc provide-clock=false"}
# For the tests, which have no sound server: another GStreamer source in its place
SOUND_SOURCE_ENV = {"sound": "XL_SCREENSHOT_SOUND_SOURCE", "mic": "XL_SCREENSHOT_MIC_SOURCE"}


def sound_source(kind):
    return os.environ.get(SOUND_SOURCE_ENV[kind]) or SOUND_SOURCES[kind]


def can_record_sound(fmt):
    """Whether recordings in this format can have sound here."""
    return (fmt != "gif" and _audio_encoder(fmt) is not None
            and _have("audioconvert", "audioresample", "audiomixer")
            and (_have("pulsesrc") or all(os.environ.get(v) for v in SOUND_SOURCE_ENV.values())))


def sound_missing_help(fmt):
    """What to install for sound, for a message."""
    if not _have("pulsesrc"):
        return "sudo apt install gstreamer1.0-pulseaudio"
    if fmt == "mp4" and not _aac_encoder():
        return "sudo apt install gstreamer1.0-libav"
    return "sudo apt install gstreamer1.0-plugins-base"


def ffmpeg():
    return shutil.which("ffmpeg")


def available_formats():
    """The formats this computer can record, best first."""
    out = []
    mkv = _have("matroskamux")
    if _h264_encoder() and _have("mp4mux", "matroskamux", "matroskademux"):
        out.append("mp4")
    if _have("vp8enc", "webmmux"):
        out.append("webm")
    if mkv and (_h264_encoder() or _have("vp8enc")) and ffmpeg():
        out.append("gif")
    return out


def default_format():
    """MP4 where it's installed: its encoder keeps up with a whole screen at
    60 frames a second, where WebM's (VP8) falls behind and skips frames."""
    return "mp4" if "mp4" in available_formats() else "webm"


def default_fps(fmt):
    """60 for MP4, so the pointer moves smoothly; WebM's encoder can't keep up
    with that, so 30; GIFs 15, which keeps them a sensible size."""
    return {"mp4": 60, "gif": GIF_FPS}.get(fmt, 30)


def default_preset():
    return "mp4-60" if "mp4" in available_formats() else "webm-30"


def preset(key):
    """(format, fps) for one of PRESET_KEYS."""
    for k, fmt, fps in PRESETS:
        if k == key:
            return fmt, fps
    raise KeyError(key)


def can_record_x11():
    return _have("ximagesrc", "videoconvert", "videorate") and bool(available_formats())


def missing_help(fmt=None):
    """What to install, for a message."""
    if gst() is None:
        return "sudo apt install gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good"
    if fmt == "mp4":
        return "sudo apt install gstreamer1.0-plugins-ugly"
    if fmt == "gif":
        return "sudo apt install ffmpeg"
    return "sudo apt install gstreamer1.0-plugins-good"


def even_rect(rect, bounds):
    """The rectangle clipped to bounds (w, h), with an even width and height
    (video encoders want them even). None if nothing is left."""
    x, y, w, h = (int(round(v)) for v in rect)
    bw, bh = bounds
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(bw, x + w), min(bh, y + h)
    w, h = (x2 - x1) // 2 * 2, (y2 - y1) // 2 * 2
    if w < 2 or h < 2:
        return None
    return x1, y1, w, h


def unused(path):
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(f"{stem}_{n}{ext}"):
        n += 1
    return f"{stem}_{n}{ext}"


def _bitrate(w, h, fps):  # WebM, and openh264enc
    """Bits per second: enough for sharp text in screen recordings."""
    return int(min(40_000_000, max(1_000_000, w * h * fps * 0.12)))


def _quote(path):
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _encoder(fmt, w, h, fps):
    """The video encoder, then the container written while recording (named "mux")."""
    threads = min(8, os.cpu_count() or 2)
    rate = _bitrate(w, h, fps)
    if fmt == "webm":
        # token-partitions lets it use several cores
        return (f"vp8enc deadline=1 cpu-used=8 threads={threads} token-partitions=2 "
                f"target-bitrate={rate} keyframe-max-dist={fps * 2}", "webmmux name=mux")
    if fmt in ("mp4", "gif"):
        # Constant quality: still parts of the screen cost almost nothing, busy
        # ones stay sharp. For a GIF, nearly lossless, as ffmpeg makes the GIF
        # from it
        quantizer = 21 if fmt == "mp4" else 10
        if _h264_encoder() == "x264enc":
            # No B-frames (frames stored out of order): an MKV keeps no
            # decoding order, so the MP4 made from it would get its timing
            # wrong, and screen recordings gain little from them
            enc = (f"video/x-raw,format=I420 ! x264enc speed-preset=veryfast pass=qual "
                   f"quantizer={quantizer} bframes=0 key-int-max={fps * 2} threads={threads}")
        elif _h264_encoder() == "openh264enc":
            enc = f"video/x-raw,format=I420 ! openh264enc bitrate={rate * (1 if fmt == 'mp4' else 3)} ! h264parse"
        else:   # a GIF without H.264: VP8, generously
            enc = (f"vp8enc deadline=1 cpu-used=8 threads={threads} token-partitions=2 "
                   f"target-bitrate={rate * 3}")
        return enc, "matroskamux name=mux"
    raise ValueError(f"unknown video format {fmt!r}")


def x11_source(rect, pointer):
    x, y, w, h = rect
    # ximagesrc's end is inclusive
    return (f"ximagesrc name=src use-damage=false show-pointer={str(bool(pointer)).lower()} "
            f"startx={x} starty={y} endx={x + w - 1} endy={y + h - 1}")


def gif_command(source, path):
    """ffmpeg, making a GIF: a palette made from every frame of this clip,
    dithering that stays put from frame to frame, only the changed part of
    each frame stored, and looping forever. (A palette from just what changes
    between frames, stats_mode=diff, left out colors that only appear later:
    a window turning from red to blue stayed red.)"""
    return [ffmpeg(), "-v", "error", "-nostdin", "-y", "-i", source,
            "-vf", "split[a][b];[a]palettegen=stats_mode=full[p];"
                   "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
            "-loop", "0", path]


class Recorder:
    def __init__(self, rect, path, fmt, fps=None, pointer=False, sound=False, mic=False, on_finished=None):
        self.rect, self.path, self.fmt = rect, path, fmt
        self.fps = fps or default_fps(fmt)
        self.pointer = pointer
        # The sound asked for: "sound" (the computer's) and "mic"; none in a GIF
        self.sounds = [kind for kind, on in (("sound", sound), ("mic", mic)) if on] if fmt != "gif" else []
        self.sound_error = None    # why the recording has no sound after all, if it was asked for
        self.on_finished = on_finished
        self.pipeline = None
        self.frames = 0            # frames grabbed from the screen (before gaps are filled)
        self.started_at = None
        self.stopped_at = None
        self.finishing = False     # recording has stopped; the file is being finished
        self._finished = False
        self._closed = False
        self._step = None          # the remuxing pipeline or ffmpeg, while finishing
        # Where the recording goes while it's made: the file itself for WebM,
        # an MKV beside it for MP4 and GIF
        self.recording_path = path if fmt == "webm" else unused(os.path.splitext(path)[0] + ".mkv")

    def description(self, sounds=None):
        x, y, w, h = self.rect
        video_encoder, mux = _encoder(self.fmt, w, h, self.fps)
        text = (f"{x11_source(self.rect, self.pointer)} ! video/x-raw,framerate={self.fps}/1 "
                f"! videoconvert ! videorate ! video/x-raw,framerate={self.fps}/1 "
                f"! queue name=q max-size-time=3000000000 max-size-buffers=0 max-size-bytes=0 "
                f"! {video_encoder} ! mux. "
                # Straight to disk, not held in memory: a recording that's cut
                # off then has everything up to the moment it stopped
                f"{mux} ! filesink name=sink buffer-mode=unbuffered location={_quote(self.recording_path)}")
        sounds = self.sounds if sounds is None else sounds
        if sounds:
            same = "audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2"
            queue = "queue max-size-time=3000000000 max-size-buffers=0 max-size-bytes=0"
            encode = f"audioconvert ! {_audio_encoder(self.fmt)} ! {queue} ! mux."
            if len(sounds) == 1:
                text += f" {sound_source(sounds[0])} ! {same} ! {queue} ! {encode}"
            else:       # both, mixed into one track
                text += f" audiomixer name=mix ! {encode}"
                for kind in sounds:
                    text += f" {sound_source(kind)} ! {same} ! {queue} ! mix."
        return text

    def start(self):
        Gst = gst()
        if Gst is None:
            raise RuntimeError("GStreamer isn't installed")
        from gi.repository import GLib
        try:
            self.pipeline = Gst.parse_launch(self.description())
            if self.sounds and self.pipeline.set_state(Gst.State.PAUSED) == Gst.StateChangeReturn.FAILURE:
                raise GLib.Error("the sound could not be recorded")
        except GLib.Error as e:
            if not self.sounds:
                raise RuntimeError(e.message) from None
            # No sound to be had (no sound server, say): the picture alone, and say so afterwards
            if self.pipeline is not None:
                self.pipeline.set_state(Gst.State.NULL)
            self.sound_error = self._bus_error() or e.message
            self.sounds = []
            self.pipeline = Gst.parse_launch(self.description())
        pad = self.pipeline.get_by_name("src").get_static_pad("src")
        pad.add_probe(Gst.PadProbeType.BUFFER, self._count)
        bus = self.pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._on_message)
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self._end(None, "the recording could not start")
            return
        self.started_at = GLib.get_monotonic_time()

    def _bus_error(self):
        """The error the pipeline has posted, if any."""
        if self.pipeline is None:
            return None
        msg = self.pipeline.get_bus().pop_filtered(gst().MessageType.ERROR)
        return msg.parse_error()[0].message if msg is not None else None

    def _count(self, pad, info):
        self.frames += 1
        return gst().PadProbeReturn.OK

    def elapsed(self):
        """Seconds recorded so far (or in all, once stopped)."""
        if self.started_at is None:
            return 0.0
        from gi.repository import GLib
        end = self.stopped_at or GLib.get_monotonic_time()
        return (end - self.started_at) / 1e6

    @property
    def recording(self):
        """True until stop() (or an error), while the screen is being recorded."""
        return self.pipeline is not None and not self._finished and not self.finishing

    def stop(self):
        """Finish the file; on_finished is called once it's complete."""
        if self.recording:
            from gi.repository import GLib
            self.stopped_at = GLib.get_monotonic_time()
            self.finishing = True
            self.pipeline.send_event(gst().Event.new_eos())

    def cancel(self):
        """Stop at once and delete the files."""
        if self.pipeline is not None and not self._finished:
            if self._step is not None and hasattr(self._step, "force_exit"):
                self._step.force_exit()
            elif self._step is not None:
                self._step.set_state(gst().State.NULL)
            self._step = None
            self._end(None, None)
            for path in {self.recording_path, self.path}:
                try:
                    os.unlink(path)
                except OSError:
                    pass

    def _on_message(self, bus, msg):
        Gst = gst()
        if msg.type == Gst.MessageType.EOS:
            self._close_pipeline()
            if self.fmt == "webm":
                self._end(self.path, None)
            elif self.fmt == "mp4":
                self._remux()
            else:
                self._make_gif()
        elif msg.type == Gst.MessageType.ERROR:
            err, debug = msg.parse_error()
            self._close_pipeline()
            kept = self.recording_path if os.path.exists(self.recording_path) else None
            self._end(kept, err.message)

    def _close_pipeline(self):
        if self.pipeline is not None and not self._closed:
            self._closed = True
            self.pipeline.get_bus().remove_signal_watch()
            self.pipeline.set_state(gst().State.NULL)

    # ---- Finishing ----

    def _remux(self):
        """MKV → MP4, without encoding again. faststart puts the MP4's index
        at the front, so it can play while it's still downloading."""
        Gst = gst()
        step = Gst.parse_launch(f"filesrc location={_quote(self.recording_path)} ! matroskademux name=demux "
                                f"mp4mux name=mux faststart=true ! filesink location={_quote(self.path)}")
        mux = step.get_by_name("mux")

        def linked(_demux, pad):
            # The demuxer's video and sound appear once it has read the file's
            # start (linking them automatically doesn't find the MP4 side's pads)
            kind = "audio_%u" if pad.get_name().startswith("audio") else "video_%u"
            sink = mux.request_pad_simple(kind) if hasattr(mux, "request_pad_simple") \
                else mux.get_request_pad(kind)
            # A queue for each: the demuxer reads both from one thread, and
            # the muxer waits for both, so without them each waits for the other
            queue = Gst.ElementFactory.make("queue")
            queue.set_property("max-size-time", 0)
            queue.set_property("max-size-buffers", 0)
            queue.set_property("max-size-bytes", 0)
            step.add(queue)
            queue.sync_state_with_parent()
            pad.link(queue.get_static_pad("sink"))
            queue.get_static_pad("src").link(sink)
        step.get_by_name("demux").connect("pad-added", linked)
        self._step = step
        bus = step.get_bus()
        bus.add_signal_watch()

        def done(_bus, msg):
            if msg.type not in (Gst.MessageType.EOS, Gst.MessageType.ERROR):
                return
            bus.remove_signal_watch()
            step.set_state(Gst.State.NULL)
            self._step = None
            if msg.type == Gst.MessageType.EOS and os.path.getsize(self.path) > 0:
                self._finish_from_mkv(self.path)
            else:
                self._kept(msg.parse_error()[0].message if msg.type == Gst.MessageType.ERROR else "")
        bus.connect("message", done)
        step.set_state(Gst.State.PLAYING)

    def _make_gif(self):
        from gi.repository import Gio, GLib
        try:
            proc = Gio.Subprocess.new(gif_command(self.recording_path, self.path),
                                      Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            self._kept(e.message)
            return
        self._step = proc

        def done(p, result):
            self._step = None
            try:
                _ok, _out, err = p.communicate_utf8_finish(result)
            except GLib.Error as e:
                err = e.message
            if self._finished:
                return
            if p.get_successful() and os.path.exists(self.path) and os.path.getsize(self.path) > 0:
                self._finish_from_mkv(self.path)
            else:
                self._kept((err or "").strip().splitlines()[-1] if (err or "").strip() else "")
        proc.communicate_utf8_async(None, None, done)

    def _finish_from_mkv(self, path):
        try:
            os.unlink(self.recording_path)
        except OSError:
            pass
        self._end(path, None)

    def _kept(self, why):
        """Finishing failed: keep the MKV, which plays, and say so."""
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) == 0:
                os.unlink(self.path)
        except OSError:
            pass
        what = "the MP4" if self.fmt == "mp4" else "the GIF"
        self._end(self.recording_path,
                  f"{what} couldn't be made ({why or 'no reason given'}); "
                  f"the recording is kept as {os.path.basename(self.recording_path)}")

    def _end(self, path, error):
        if self._finished:
            return
        self._finished = True
        self.finishing = False
        self._close_pipeline()
        if self.on_finished is not None:
            self.on_finished(path, error)


def first_frame(path):
    """A video's first frame, as a GdkPixbuf (for the thumbnail), or None."""
    return probe(path)[0]


def probe(path):
    """(first frame as a GdkPixbuf, length in seconds); either can be None."""
    from gi.repository import GdkPixbuf, GLib
    if path.lower().endswith(".gif"):
        # (GdkPixbuf can't be trusted to count a GIF's frames, so no length)
        try:
            return GdkPixbuf.Pixbuf.new_from_file(path), None
        except GLib.Error:
            return None, None
    Gst = gst()
    if Gst is None:
        return None, None
    pipe = Gst.parse_launch(f"filesrc location={_quote(path)} ! decodebin ! videoconvert "
                            f"! video/x-raw,format=RGB ! appsink name=s sync=false")
    pipe.set_state(Gst.State.PAUSED)
    try:
        sample = pipe.get_by_name("s").emit("try-pull-preroll", 5 * Gst.SECOND)
        if sample is None:
            return None, None
        ok, nanos = pipe.query_duration(Gst.Format.TIME)
        seconds = nanos / Gst.SECOND if ok and nanos > 0 else None
        caps = sample.get_caps().get_structure(0)
        w, h = caps.get_value("width"), caps.get_value("height")
        buf = sample.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return None, None
        try:
            data = GLib.Bytes.new(bytes(info.data))
        finally:
            buf.unmap(info)
        stride = len(data.get_data()) // h
        return GdkPixbuf.Pixbuf.new_from_bytes(data, GdkPixbuf.Colorspace.RGB, False, 8, w, h, stride), seconds
    finally:
        pipe.set_state(Gst.State.NULL)
