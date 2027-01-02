from common import *
from xlshared.ui import add_icon_search_path
from xlannotate.window import AnnotateWindow
start_wm(); add_icon_search_path()
# xl-Annotate making room for notes: the Resize sidebar in Size mode, previewing a bigger canvas
# with the picture on the right
picture = GdkPixbuf.Pixbuf.new_from_file(f"{OUT}/annotated-image.png")
picture = picture.scale_simple(picture.get_width() // 2, picture.get_height() // 2, GdkPixbuf.InterpType.HYPER)
win = AnnotateWindow(); win.load_pixbuf(picture, name="lake.png"); win.resize(1000, 640); win.move(40, 40)
win.show_all(); settle(1.2)
win.resize_btn.set_active(True); settle(0.6)
win.resize_size_mode.set_active(True); settle(0.4)
win.resize_lock.set_active(False)
win.resize_w.set_value(int(picture.get_width() * 1.5)); win.resize_h.set_value(int(picture.get_height() * 1.15))
win.resize_place[(2, 1)].set_active(True); settle(0.3)
win.resize_fill.set_active_id("white"); settle(1.0)
raw = grab(win); save(decorate(raw), "resize")
print("resize window", raw.get_width(), raw.get_height())
