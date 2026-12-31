"""Playing a recording in xl-Screenshot's window, where the thumbnail is.

VideoPlayer: GStreamer decodes the video, scaled to the size it's drawn at
(so even 1080p at 60 frames a second stays light), into frames that the
window draws itself; no other video package is needed. GifPlayer: GTK plays
a GIF's frames. Both call on_frame() when there's a new frame to draw
(frame() gives it, as a cairo surface or a GdkPixbuf) and on_end() when it
has played to the end.
"""

import threading

from gi.repository import GLib, GdkPixbuf

from . import recorder

TICK_MS = 100       # how often the position is read, for the slider


class VideoPlayer:
    has_timeline = True

    def __init__(self, path, size, on_frame, on_end):
        import cairo
        self._cairo = cairo
        Gst = self.Gst = recorder.gst()
        self.on_frame = on_frame
        self.on_end = on_end
        self._lock = threading.Lock()
        self._latest = None         # (width, height, stride, bytes) from GStreamer's thread
        self._queued = False
        self._surface = None
        self.ended = False
        self.pipe = Gst.ElementFactory.make("playbin", None)
        self.pipe.set_property("uri", GLib.filename_to_uri(path, None))
        # The sound, if the recording has any, to the speakers (with no sound server, GStreamer's
        # automatic choice quietly drops it)
        self.pipe.set_property("audio-sink", Gst.ElementFactory.make("autoaudiosink", None)
                               or Gst.ElementFactory.make("fakesink", None))
        sink = Gst.parse_bin_from_description(
            "videoconvert ! videoscale ! capsfilter name=size ! appsink name=out", True)
        self.capsfilter = sink.get_by_name("size")
        appsink = sink.get_by_name("out")
        appsink.set_property("emit-signals", True)
        appsink.set_property("max-buffers", 2)
        appsink.set_property("drop", True)
        appsink.connect("new-sample", self._on_sample, "pull-sample")
        appsink.connect("new-preroll", self._on_sample, "pull-preroll")
        self.pipe.set_property("video-sink", sink)
        self.set_size(*size)
        bus = self.pipe.get_bus()
        bus.add_signal_watch()
        self._bus_handler = bus.connect("message", self._on_message)
        self.pipe.set_state(Gst.State.PAUSED)
        self.pipe.get_state(5 * Gst.SECOND)
        ok, nanos = self.pipe.query_duration(Gst.Format.TIME)
        self.duration = nanos / Gst.SECOND if ok and nanos > 0 else None

    def set_size(self, width, height):
        """The size frames are drawn at (they're scaled to it as they're decoded)."""
        width, height = max(2, int(width)), max(2, int(height))
        caps = self.Gst.Caps.from_string(
            f"video/x-raw,format=BGRx,width={width},height={height},pixel-aspect-ratio=1/1")
        self.capsfilter.set_property("caps", caps)

    def _on_sample(self, appsink, pull):
        """(GStreamer's thread) Keep the newest frame; the window draws it.
        A paused video's frame is its "preroll": pulling an ordinary sample
        then would wait forever."""
        sample = appsink.emit(pull)
        if sample is None:
            return self.Gst.FlowReturn.OK
        s = sample.get_caps().get_structure(0)
        w, h = s.get_value("width"), s.get_value("height")
        buf = sample.get_buffer()
        ok, info = buf.map(self.Gst.MapFlags.READ)
        if ok:
            try:
                data = bytearray(info.data)
            finally:
                buf.unmap(info)
            with self._lock:
                self._latest = (w, h, len(data) // h, data)
                queue = not self._queued
                self._queued = True
            if queue:
                GLib.idle_add(self._deliver)
        return self.Gst.FlowReturn.OK

    def _deliver(self):
        with self._lock:
            latest, self._latest = self._latest, None
            self._queued = False
        if latest is not None and self.pipe is not None:
            w, h, stride, data = latest
            self._surface = self._cairo.ImageSurface.create_for_data(
                data, self._cairo.FORMAT_RGB24, w, h, stride)
            self.on_frame()
        return False

    def frame(self):
        return self._surface

    def _on_message(self, bus, msg):
        if msg.type == self.Gst.MessageType.EOS:
            self.ended = True
            self.pipe.set_state(self.Gst.State.PAUSED)
            self.on_end()
        elif msg.type == self.Gst.MessageType.ERROR:
            err, _debug = msg.parse_error()
            print(f"Could not play the video: {err.message}")
            self.ended = True
            self.on_end()

    def play(self):
        if self.ended:
            self.seek(0)
            self.ended = False
        self.pipe.set_state(self.Gst.State.PLAYING)

    def pause(self):
        self.pipe.set_state(self.Gst.State.PAUSED)

    def is_playing(self):
        return self.pipe.get_state(0)[1] == self.Gst.State.PLAYING

    def position(self):
        ok, nanos = self.pipe.query_position(self.Gst.Format.TIME)
        return nanos / self.Gst.SECOND if ok else 0.0

    def seek(self, seconds):
        self.ended = False
        self.pipe.seek_simple(self.Gst.Format.TIME,
                              self.Gst.SeekFlags.FLUSH | self.Gst.SeekFlags.ACCURATE,
                              int(max(0.0, seconds) * self.Gst.SECOND))

    def stop(self):
        if self.pipe is not None:
            bus = self.pipe.get_bus()
            bus.disconnect(self._bus_handler)
            bus.remove_signal_watch()
            self.pipe.set_state(self.Gst.State.NULL)
            self.pipe = None


class GifPlayer:
    """A GIF's frames, at their own pace, over and over (as GIFs play)."""
    has_timeline = False
    duration = None

    def __init__(self, path, size, on_frame, on_end):
        self.on_frame = on_frame
        self.anim = GdkPixbuf.PixbufAnimation.new_from_file(path)
        self.it = None
        self._timer = None
        self.ended = False
        self._pixbuf = self.anim.get_static_image()

    def set_size(self, width, height):
        pass                # drawn scaled, like the thumbnail

    def frame(self):
        return self._pixbuf

    def play(self):
        if self._timer is not None:
            return
        self.it = self.anim.get_iter(None)
        self._show()

    def _show(self):
        self._pixbuf = self.it.get_pixbuf()
        self.on_frame()
        delay = self.it.get_delay_time()
        if delay < 0:
            self._timer = None
            return False
        self._timer = GLib.timeout_add(max(20, delay), self._next)
        return False

    def _next(self):
        self.it.advance(None)
        return self._show()

    def pause(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def is_playing(self):
        return self._timer is not None

    def position(self):
        return 0.0

    def seek(self, seconds):
        pass

    def stop(self):
        self.pause()


def player_for(path, size, on_frame, on_end):
    """A player for the recording at path, drawing frames at size (w, h)."""
    if path.lower().endswith(".gif"):
        return GifPlayer(path, size, on_frame, on_end)
    return VideoPlayer(path, size, on_frame, on_end)
