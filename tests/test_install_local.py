"""install-local.sh, run from a folder whose name has spaces, quotes, & | $ `
and a backslash: every menu entry and the Nemo item must still start this
folder's commands. A % in the name is refused with a message."""
import helpers  # noqa: F401  (paths, a temporary home folder, English)
import os, shutil, subprocess, tempfile
from gi.repository import GLib

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

def copy_checkout(name):
    """This checkout (what the script needs) in a folder called name."""
    folder = os.path.join(tempfile.mkdtemp(), name)
    shutil.copytree(helpers.ROOT, folder, symlinks=True,
                    ignore=shutil.ignore_patterns(".git", "__pycache__", "docs", "tests", "debian"))
    return folder

def run(folder, *args):
    env = dict(os.environ, XDG_DATA_HOME=SHARE)
    return subprocess.run([os.path.join(folder, "install-local.sh"), *args],
                          capture_output=True, text=True, env=env)

SHARE = tempfile.mkdtemp()
ODD = 'odd & name | "quoted" $HOME `tick` back\\slash'
folder = copy_checkout(ODD)
r = run(folder)
check(f"installs from a folder called {ODD!r} (exit {r.returncode})", r.returncode == 0)

# What a menu or Nemo reads: each Exec line, unescaped and split as they do
entries = [("applications/io.github.xlcheese.XlScreenshot.desktop", "Desktop Entry", "xl-screenshot", []),
           ("applications/io.github.xlcheese.XlScreenshot.desktop", "Desktop Action selection", "xl-screenshot", ["--selection"]),
           ("applications/io.github.xlcheese.XlAnnotate.desktop", "Desktop Entry", "xl-annotate", ["%F"]),
           ("nemo/actions/xl-annotate.nemo_action", "Nemo Action", "xl-annotate", ["%F"])]
for path, group, command, rest in entries:
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(os.path.join(SHARE, path), GLib.KeyFileFlags.NONE)
        ok, argv = GLib.shell_parse_argv(kf.get_string(group, "Exec"))
    except GLib.Error as e:
        check(f"{path} [{group}]: readable ({e})", False)
        continue
    want = os.path.join(folder, "usr", "bin", command)
    check(f"{os.path.basename(path)} [{group}]: starts this folder's {command}, then {rest}",
          argv == [want, *rest] and os.path.isfile(argv[0]))

r = run(folder, "--uninstall")
check("--uninstall removes them again",
      r.returncode == 0 and not os.path.exists(os.path.join(SHARE, entries[0][0])))

# A % can't be written into a menu entry safely: refused, nothing written
SHARE = tempfile.mkdtemp()
pct = copy_checkout("100% done")
r = run(pct)
check(f"a folder with % in its name: refused with a message (exit {r.returncode})",
      r.returncode == 1 and "%" in r.stderr and not os.path.exists(os.path.join(SHARE, "applications")))

print("FAILURES:", fails or "none")
raise SystemExit(1 if fails else 0)
