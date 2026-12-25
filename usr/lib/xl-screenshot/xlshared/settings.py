"""Where both apps keep their settings, and saving them safely."""

import json
import os
import tempfile

from gi.repository import GLib


def config_dir(name):
    """The app's settings folder: ~/.config/<name>, or under
    $XDG_CONFIG_HOME for someone who has moved their settings elsewhere."""
    return os.path.join(GLib.get_user_config_dir(), name)


def save_json(path, data):
    """Write data as JSON to path, safely: into a new file beside it, then
    swapped in for the old one in a single step. A crash or a power cut
    part-way through leaves the old settings in place, never half a file.

    Raises OSError if it can't be saved (the old file is then untouched)."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def folder_or_empty(value):
    """A remembered folder, if it's still there; "" (none) otherwise."""
    return value if isinstance(value, str) and value and os.path.isdir(value) else ""
