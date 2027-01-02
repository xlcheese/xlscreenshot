from common import *
from xlshared.ui import add_icon_search_path
from xlannotate.window import AnnotateWindow
start_wm(); add_icon_search_path()
# xl-Annotate making room for notes: Resize in Size mode, previewing a bigger canvas
picture = GdkPixbuf.Pixbuf.new_from_file(f"{OUT}/annotated-image.png")
picture = picture.scale_simple(picture.get_width() // 2, picture.get_height() // 2, GdkPixbuf.InterpType.HYPER)
win = AnnotateWindow(); win.load_pixbuf(picture, name="lake.png"); win.resize(1000, 640); win.move(40, 40)
win.show_all(); settle(1.2)
win.resize_btn.set_active(True); settle(0.6)
win.resize_size_mode.set_active(True); settle(0.4)
win.resize_pct.set_value(130); win.resize_x.set_value(0); settle(0.3)
win.resize_fill.set_active_id("white"); settle(1.0)
raw = grab(win); save(decorate(raw), "resize")
print("resize window", raw.get_width(), raw.get_height())
