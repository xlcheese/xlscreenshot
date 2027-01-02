# xl-Screenshot and xl-Annotate: User Guide

Two small apps that come in one package: **xl-Screenshot** takes screenshots
and records the screen, and **xl-Annotate** marks up pictures with arrows,
boxes, text and more. This guide goes through what each one does and where to
find it. For installing, see the [front page](../README.md#installing).

- [xl-Screenshot](#xl-screenshot)
  - [Taking a screenshot](#taking-a-screenshot)
  - [After a capture](#after-a-capture)
  - [Recording the screen](#recording-the-screen)
  - [The menu](#the-menu)
  - [The system tray](#the-system-tray)
  - [Keyboard shortcuts and the command line](#keyboard-shortcuts-and-the-command-line)
- [xl-Annotate](#xl-annotate)
  - [Opening a picture](#opening-a-picture)
  - [The drawing tools](#the-drawing-tools)
  - [Colors, size and style](#colors-size-and-style)
  - [Changing marks](#changing-marks)
  - [Crop, Resize, Rotate and Flip](#crop-resize-rotate-and-flip)
  - [Saving and copying](#saving-and-copying)
  - [Keyboard shortcuts](#keyboard-shortcuts)
- [Where things are kept](#where-things-are-kept)
- [Questions](#questions)

---

## xl-Screenshot

<p align="center">
  <img src="screenshots/xl-screenshot-empty-light.png" width="420"
       alt="xl-Screenshot ready to capture, with Screens, Screen, Window and Selection buttons and a Delay box">
</p>

Open it from the menu (Accessories → xl-Screenshot). The switch in the middle
of the header bar picks what it does: the **camera** takes screenshots, the
**video camera** records video. Everything else works the same way in both.

### Taking a screenshot

Choose what to capture:

| Button | Captures |
|---|---|
| **Screens** | every monitor at once (only shown with more than one; its icon is drawn from your own monitor layout) |
| **Screen** | the monitor the pointer is on |
| **Window** | a window you pick: move over it and click. Esc cancels |
| **Selection** | an area you drag over the screen |

**Delay** waits that many seconds (up to 11) before capturing, so you have time
to open a menu or hover over something.

**Selection** darkens the screen and lets you drag a box. With *Accurate
Selection* (the usual way), you can then move the box or pull its handles, and
press **Capture Selection**. The box's size is shown as you go. With
*Fast Selection* (in the menu), the capture is taken as soon as you let go of
the mouse. Esc cancels either way, and during a delay too.

**Window** captures look like the window does on screen: rounded corners, and
a soft shadow if *Include Window Shadow* is on.

### After a capture

<p align="center">
  <img src="screenshots/xl-screenshot-light.png" width="380"
       alt="xl-Screenshot with a capture in its thumbnail, and Annotate, Save and Copy buttons">
</p>

The capture shows in the window, with its size underneath:

- **Save** (the arrow in the header bar) asks where to save it. Pictures/xl-Screenshot
  is offered first, with a name made from the date and time.
- **Copy** puts it on the clipboard, to paste into a chat, an email or a document.
- **Annotate** (or double-click the picture) opens it in xl-Annotate. Press
  **Done** there to bring the marked-up picture back.

The capture waits until you save it. Take another, and the new one replaces it:
a note offers *Save It* for a few seconds if the old one wasn't saved.

### Recording the screen

<p align="center">
  <img src="screenshots/xl-screenshot-video-light.png" width="380"
       alt="xl-Screenshot in Video mode, showing the first frame of a recording with a play button and a slider">
</p>

Recording works on X11 (Linux Mint's usual session). Flip the switch to the
video camera (the window's title becomes *xl-Screen Recorder*), then choose
Screens, Screen, Window or Selection as for a screenshot. After the delay,
recording starts:

- A **blinking red light** appears in the system tray, with the time so far in
  its tooltip. **Click it to stop**, or right-click for *Stop and Discard*.
- Recording a Window or a Selection, a **thin red line** just outside the area
  shows what's being recorded. It isn't in the video, and clicks go through
  it. *Show Recording Frame* in the menu turns it off.
- `xl-screenshot --stop` stops it too, so you can put it on a keyboard shortcut.

When it stops, the window shows the video's first frame. **Click it** (or press
Space) to play it right there, with a slider to move through it. **Open With**
opens it in another app, such as a video player or editor. **Save** and **Copy**
work as for a screenshot: Videos/xl-Screenshot is offered first, and Copy copies
the file, to paste into Nemo or a chat.

Choose the kind of video in the menu's **Video** part:

| Format | Good for |
|---|---|
| **MP4, 60 fps** | the smoothest; plays almost anywhere |
| **MP4, 30 fps** | smaller files |
| **WebM, 30 fps** | when MP4 isn't installed (it needs `gstreamer1.0-plugins-ugly`) |
| **GIF, 15 fps** | short clips for chats and web pages; no sound |

The **Sound** part adds the computer's sound (what the speakers play), your
microphone (the one chosen in Sound settings), or both, mixed into one track.

A video is kept on disk while it's being recorded, so a crash or a power cut
still leaves a video that plays.

### The menu

<p align="center">
  <img src="screenshots/xl-screenshot-menu-light.png" width="380"
       alt="xl-Screenshot's menu, with Options, Help, Screenshot, Video and Sound parts in two columns">
</p>

The menu (top left, or F10) shows all its parts at once. It stays open while
you tick things, so you can set several at a time; click outside it or press
Esc to close it.

| Part | What's there |
|---|---|
| **Options** | *Include Pointer* (in screenshots and videos); *Include Window Shadow*; the two tray icons; *Accurate* or *Fast Selection*; *Keep Unsaved Capture* |
| **Screenshot** | PNG (exact, the usual choice), JPEG (smaller files, for photos) or WebP |
| **Video** | the formats above, and *Show Recording Frame* |
| **Sound** | *Record Computer Sound* and *Record Microphone* |
| **Help** | *About* |

With **Keep Unsaved Capture** on (it is to start with), an unsaved screenshot
or video is still there the next time xl-Screenshot opens. With it off, closing
the window forgets an unsaved screenshot and sends an unsaved video to the
Trash.

### The system tray

Two tray icons can be turned on in the menu, each on its own:

- **Show in System Tray**: the camera icon. Click it for a Selection
  screenshot; right-click for Show, Screen, Window, Selection and Quit.
- **Show Recorder in System Tray**: the record-button icon. The same, but it
  records video instead.

Each does its own thing, whichever way the window's switch is set. While
either is on, closing the window only hides it, and xl-Screenshot starts when
you log in, ready in the tray. Turn both off to stop that.

### Keyboard shortcuts and the command line

In the window, **F10** opens the menu and **Space** plays or pauses a video.
**Esc** cancels a delay, a Selection or picking a window.

xl-Screenshot can also capture with no window at all, from a script or a
keyboard shortcut (System Settings → Keyboard → Shortcuts → Custom Shortcuts):

```bash
xl-screenshot --selection --clipboard          # draw an area, copy it
xl-screenshot --focused --shadow               # the window you're using, saved to Pictures
xl-screenshot --record --selection             # draw an area and record it...
xl-screenshot --stop                           # ...until this is run
```

`xl-screenshot --help` lists every option, and the
[front page](../README.md#running-from-this-folder) explains them.

---

## xl-Annotate

<p align="center">
  <img src="screenshots/xl-annotate-light.png" width="700"
       alt="xl-Annotate marking a hiking trail on a mountain lake picture with a dotted line, numbered steps, a note, an arrow and a loupe">
</p>

### Opening a picture

- From xl-Screenshot, with **Annotate** or a double-click on the capture.
- From the menu (Graphics → xl-Annotate), then **Open** (Ctrl+O), or paste a
  picture with Ctrl+V.
- In Nemo, right-click a picture and choose **Annotate Image…** (or
  Open With → xl-Annotate).

### The drawing tools

The tool bar, from left to right:

| Tool | What it does |
|---|---|
| **Undo, Redo** | step back and forward through every change |
| **Select** | pick a mark to move, reshape, restyle or delete it |
| **Arrow**, **Line** | drag from one end to the other. Pull the middle handle afterwards to curve it |
| **Freehand** | draw with the mouse. Rough lines, arrows, circles and boxes are tidied into clean shapes (see below) |
| **Ink pen** | thicker where you draw slowly, thinner where you draw fast (and it follows a drawing tablet's pressure) |
| **Rectangle**, **Ellipse** | drag from corner to corner |
| **Highlighter** | drag a box over text to mark it, like a marker pen |
| **Text** | click where it goes and type. Enter finishes, Shift+Enter starts a new line. A fill color puts a box behind it |
| **Numbered steps** | each click adds the next number: 1, 2, 3… |
| **Pixelate** | drag over something to hide it, such as a name or a password |
| **Loupe** | drag to make a round magnifying glass over a detail |

Hold **Shift** while drawing for straight lines at 45° steps, squares and
circles.

**Tidying up:** when Freehand recognizes a shape, it swaps your stroke for a
clean one. If you wanted your own drawing, click **Keep My Drawing** in the
note that appears, or turn off *Tidy Up Freehand Drawings* in the menu.

### Colors, size and style

- **The color panel** on the left: the two squares at the top are the
  **line color** (front) and the **fill color** (back). Click one, then pick a
  color below (the checkerboard is no color, for no fill). The arrows swap
  them. **Solid** and **Sheer** (see-through) set how the fill looks.
- **The line styles** (solid, dashed, dotted) and the **shadow** button sit
  after the drawing tools.
- **The slider** sets the size: how thick a line is, how big the text or the
  numbers are, how big the pixelated blocks are, how big the loupe is.
- **The font** button appears for Text.

Changing any of these changes the selected mark, and the next ones you draw.

### Changing marks

Every mark stays editable until you save. With **Select**:

- Click a mark to select it. Drag it to move it (hold Shift to go straight
  across or down).
- Pull its handles to reshape it. Curved arrows and lines have a handle in the middle.
- Double-click text to edit it.
- **Delete** removes it, **Esc** lets go of it.

Marks follow the picture when it's cropped, resized, rotated or flipped.

### Crop, Resize, Rotate and Flip

The last three buttons change the picture itself. Undo reverses each of them.

**Crop:** drag a box over the part to keep, then move it or pull its handles.
The panel by the Crop button takes exact positions and sizes. **Enter** (or
*Crop*) keeps just that part; **Esc** (or *Cancel*) leaves the picture as it
was. While cropping, the other buttons wait until you're done.

<p align="center">
  <img src="screenshots/xl-annotate-resize-light.png" width="700"
       alt="xl-Annotate's Resize sidebar in Size mode, making the canvas bigger with white space left of the picture">
</p>

**Resize** opens a sidebar on the right (the color panel makes way for it).
It has two modes:

- **Scale** stretches or shrinks the picture itself. Type a width, a height or
  a percentage; *Keep proportions* keeps its shape.
- **Size** changes the canvas around the picture without stretching it: make
  it bigger for room to write notes, or smaller to trim the edges. **Place**
  puts the picture in one of nine spots on the new canvas: a corner, an edge
  or the middle (each button shows where). On a smaller canvas, it's the part
  that's kept. **Fill** chooses what fills the new space: white, black,
  transparent or the current color.

The picture shows the change as you type, before you press **Resize**, and
shrinks to fit beside the sidebar, so every edge of the new canvas is in
sight (the zoom at the bottom right shows by how much). **Reset** goes back to
the picture's own size; **Cancel** (or Esc) closes the sidebar and leaves the
picture as it was. While it's open, the other buttons wait.

**Rotate and Flip:** turn the picture a quarter turn either way, or flip it
across or up and down. Shortcuts: **R** and **Shift+R** rotate, **L** and
**Shift+L** flip.

### Saving and copying

- **Save** (Ctrl+S) saves over the picture; **Save As** (Shift+Ctrl+S) asks
  for a new name. PNG keeps the picture exactly, JPEG makes smaller files.
- **Copy** (Ctrl+C) puts the marked-up picture on the clipboard.
- Opened from xl-Screenshot, there's one **Done** button instead: the picture
  goes back to xl-Screenshot, to save or copy there.

Saving flattens the marks into the picture, so they can no longer be changed
in the saved file. Closing with unsaved changes asks first.

### Keyboard shortcuts

| Keys | Does |
|---|---|
| Ctrl+O, Ctrl+S, Shift+Ctrl+S | Open, Save, Save As |
| Ctrl+C, Ctrl+V | copy the picture, paste a picture |
| Ctrl+Z, Shift+Ctrl+Z (or Ctrl+Y) | Undo, Redo |
| Delete, Esc | delete the selected mark, let go of it |
| Shift (while drawing or moving) | 45° lines, squares and circles; straight moves |
| Ctrl++, Ctrl+−, Ctrl+scroll | zoom in and out |
| Ctrl+0, Ctrl+1 | fit the window, actual size |
| R, Shift+R | rotate right, left |
| L, Shift+L | flip across, up and down |
| Enter, Esc (in Crop) | crop, cancel |

---

## Where things are kept

| What | Where |
|---|---|
| Screenshots (offered first) | `~/Pictures/xl-Screenshot` |
| Videos (offered first) | `~/Videos/xl-Screenshot` |
| A capture waiting to be saved | `~/.cache/xl-screenshot` |
| Settings | `~/.config/xl-screenshot` |
| The login entry (while a tray icon is on) | `~/.config/autostart/io.github.xlcheese.XlScreenshot.desktop` |

## Questions

**Recording says it isn't possible.** Recording needs X11, Linux Mint's usual
session. It isn't possible on Cinnamon's Wayland session yet (Linux Mint plans
to make it possible in Mint 28). Screenshots work on both.

**There's no MP4 or GIF choice.** MP4 needs `gstreamer1.0-plugins-ugly` and
GIF needs `ffmpeg`. The package recommends both, so apt normally installs them:

```bash
sudo apt install gstreamer1.0-plugins-ugly ffmpeg
```

**There's no tray icon choice.** The tray icons need Mint's tray support,
which comes with Linux Mint; elsewhere, install `gir1.2-xapp-1.0`.

**Something doesn't work, or you have an idea?** Please say so in an
[issue](https://github.com/xlcheese/xlscreenshot/issues).
