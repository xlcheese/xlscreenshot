"""Recording the screen to a video file, with GStreamer.

    recorder = Recorder((x, y, w, h), "/path/clip.webm", "webm",
                        fps=30, pointer=True, on_finished=done)
    recorder.start()
    ...
    recorder.stop()        # done(path) once the file is complete, or done(None, error)

On X11 the picture comes from the desktop itself (ximagesrc), cropped to the
rectangle, which is in real pixels. The rest of the chain (frame rate,
encoding, the file) doesn't care where the picture comes from, so a Wayland
source can be added here once Linux Mint offers one.

GStreamer is imported only when recording, so the app still starts without it.
"""

import os

FORMATS = ("webm", "mp4")           # every format that can be asked for
VIDEO_EXT = {"webm": ".webm", "mp4": ".mp4"}
EXT_TO_VIDEO = {".webm": "webm", ".mp4": "mp4", ".m4v": "mp4"}
FPS_CHOICES = (15, 24, 30, 60)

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


def available_formats():
    """The formats this computer can record, best first."""
    out = []
    if _have("vp8enc", "webmmux"):
        out.append("webm")
    if _h264_encoder() and _have("mp4mux"):
        out.append("mp4")
    return out


def default_format():
    """MP4 where it's installed: its encoder keeps up with a whole screen at
    60 frames a second, where WebM's (VP8) falls behind and skips frames."""
    return "mp4" if "mp4" in available_formats() else "webm"


def default_fps(fmt):
    """60 for MP4, so the pointer moves smoothly; WebM's encoder can't keep up
    with that, so 30."""
    return 60 if fmt == "mp4" else 30


def can_record_x11():
    return _have("ximagesrc", "videoconvert", "videorate") and bool(available_formats())


def missing_help(fmt=None):
    """What to install, for a message."""
    if gst() is None:
        return "sudo apt install gir1.2-gstreamer-1.0 gstreamer1.0-plugins-good"
    if fmt == "mp4":
        return "sudo apt install gstreamer1.0-plugins-ugly"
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


def _bitrate(w, h, fps):  # WebM, and openh264enc
    """Bits per second: enough for sharp text in screen recordings."""
    return int(min(40_000_000, max(1_000_000, w * h * fps * 0.12)))


def _encoder(fmt, w, h, fps):
    threads = min(8, os.cpu_count() or 2)
    rate = _bitrate(w, h, fps)
    if fmt == "webm":
        # token-partitions lets it use several cores
        return (f"vp8enc deadline=1 cpu-used=8 threads={threads} token-partitions=2 "
                f"target-bitrate={rate} keyframe-max-dist={fps * 2} ! webmmux")
    if fmt == "mp4":
        if _h264_encoder() == "x264enc":
            # Constant quality: still parts of the screen cost almost nothing,
            # busy ones stay sharp
            enc = (f"x264enc speed-preset=veryfast pass=qual quantizer=21 "
                   f"key-int-max={fps * 2} threads={threads}")
        else:
            enc = f"openh264enc bitrate={rate} ! h264parse"
        return f"video/x-raw,format=I420 ! {enc} ! mp4mux"
    raise ValueError(f"unknown video format {fmt!r}")


def x11_source(rect, pointer):
    x, y, w, h = rect
    # ximagesrc's end is inclusive
    return (f"ximagesrc name=src use-damage=false show-pointer={str(bool(pointer)).lower()} "
            f"startx={x} starty={y} endx={x + w - 1} endy={y + h - 1}")


class Recorder:
    def __init__(self, rect, path, fmt, fps=None, pointer=False, on_finished=None):
        self.rect, self.path, self.fmt = rect, path, fmt
        self.fps = fps or default_fps(fmt)
        self.pointer = pointer
        self.on_finished = on_finished
        self.pipeline = None
        self.frames = 0            # frames grabbed from the screen (before gaps are filled)
        self.started_at = None
        self._finished = False

    def description(self):
        x, y, w, h = self.rect
        location = self.path.replace("\\", "\\\\").replace('"', '\\"')
        return (f"{x11_source(self.rect, self.pointer)} ! video/x-raw,framerate={self.fps}/1 "
                f"! videoconvert ! videorate ! video/x-raw,framerate={self.fps}/1 "
                f"! queue name=q max-size-time=3000000000 max-size-buffers=0 max-size-bytes=0 "
                f"! {_encoder(self.fmt, w, h, self.fps)} ! filesink name=sink location=\"{location}\"")

    def start(self):
        Gst = gst()
        if Gst is None:
            raise RuntimeError("GStreamer isn't installed")
        from gi.repository import GLib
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

    def _count(self, pad, info):
        self.frames += 1
        return gst().PadProbeReturn.OK

    def elapsed(self):
        """Seconds recorded so far."""
        if self.started_at is None:
            return 0.0
        from gi.repository import GLib
        return (GLib.get_monotonic_time() - self.started_at) / 1e6

    @property
    def recording(self):
        return self.pipeline is not None and not self._finished

    def stop(self):
        """Finish the file; on_finished is called once it's complete."""
        if self.recording:
            self.pipeline.send_event(gst().Event.new_eos())

    def cancel(self):
        """Stop at once and delete the file."""
        if self.pipeline is not None:
            self._end(None, None)
            try:
                os.unlink(self.path)
            except OSError:
                pass

    def _on_message(self, bus, msg):
        Gst = gst()
        if msg.type == Gst.MessageType.EOS:
            self._end(self.path, None)
        elif msg.type == Gst.MessageType.ERROR:
            err, debug = msg.parse_error()
            self._end(None, err.message)

    def _end(self, path, error):
        if self._finished:
            return
        self._finished = True
        bus = self.pipeline.get_bus()
        bus.remove_signal_watch()
        self.pipeline.set_state(gst().State.NULL)
        if self.on_finished is not None:
            self.on_finished(path, error)
