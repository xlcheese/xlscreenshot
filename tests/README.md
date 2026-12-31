# Tests

About 800 checks in 41 suites, covering both apps: captures and the Selection
overlay (including on HiDPI screens and across several monitors), the Screens
button, window picking and X11 window pictures, Wayland through a stand-in
for Cinnamon's screenshot service (on Weston), command-line captures, video
recording, the clipboard, the tray icon, Esc to cancel, every xl-Annotate tool and style
option, freehand tidying, undo, crop, zoom, saving, the settings, the
translations, `install-local.sh`, and starting the programs.

They open real windows on a virtual screen (Xvfb), so they don't disturb your
desktop, and each uses a new empty home folder, so your settings are never
touched.

## Running them

```bash
sudo apt install xvfb openbox dbus xdotool x11-utils python3-xlib gettext weston \
    gir1.2-gst-plugins-base-1.0 gstreamer1.0-plugins-good gstreamer1.0-plugins-ugly gstreamer1.0-libav
make check
```

or, for just some of them (any part of a suite's name):

```bash
tests/run-tests tidy annotate
```

A full run takes a few minutes. Each suite prints one line:

```
  ok    test_annotate           63 checks
  ok    test_tools              75 checks
  ...
41 suites passed, 0 failed, 813 checks in all.
```

When something fails, the failing checks are listed under the suite's name.
To see a suite's full output, run it on its own:

```bash
xvfb-run -a -s "-screen 0 1280x800x24" python3 tests/test_tools.py
```

Some suites also save pictures of the windows they checked. Set
`XL_TEST_PICTURES=/some/folder` to keep them for a look.

## The package

`tests/check-package` builds the package two ways: the `.deb`, as for a
GitHub release, and the source package, as uploaded to the PPA, with the
`.deb` built from that alone, as Launchpad does. It checks that both hold the
same files, that everything the apps need is in them (every Python module,
the menu entries, icons, man pages and translations), and that lintian,
Debian's package checker, finds no errors or warnings.

```bash
sudo apt install build-essential dpkg-dev debhelper dh-python gettext lintian
tests/check-package
```

## On GitHub

Every push runs the whole set, and builds and checks the package, on Ubuntu
24.04 (the base of Linux Mint 22): see the Actions tab. The result shows as
the badge at the top of the README.

## Writing a new test

Start the file with `import helpers` (it sets up the paths, a temporary home
folder and English text), print `PASS <what>` or `FAIL <what>` for each
check, and finish with `FAILURES: none` when all is well. `run-tests` picks up
any `test_*.py` or `test_*.sh` file in this folder.
