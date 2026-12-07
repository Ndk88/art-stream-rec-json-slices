"""settings.json load/save for the recorder (R05).

Pure logic: no tkinter, no printing. ``load_settings`` never raises:
a missing or broken file gives a fresh copy of ``DEFAULTS``.
"""

import json
import os
from collections.abc import Mapping
from pathlib import Path

from recorder.core.fields import DEFAULTS
from recorder.core.writer import COMPRESSION_METHODS

SETTINGS_FILE: str = "settings.json"


def load_settings(path: Path) -> dict[str, str]:
    """Load settings from ``path``.

    Starts from a copy of ``DEFAULTS`` and replaces a value only when the
    file holds a ``str`` for that key. Unknown keys are ignored. Returns
    the untouched copy when the file is missing, unreadable, not valid
    JSON or not a JSON object.
    """
    values = dict(DEFAULTS)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return values
    if not isinstance(doc, dict):
        return values
    for key in DEFAULTS:
        file_value = doc.get(key)
        if isinstance(file_value, str):
            values[key] = file_value
    if values["compression"] not in COMPRESSION_METHODS:
        values["compression"] = DEFAULTS["compression"]
    return values


def save_settings(path: Path, values: Mapping[str, str]) -> None:
    """Atomically write settings to ``path``.

    Keeps exactly the ``DEFAULTS`` keys in their order (unknown keys are
    dropped, missing keys fall back to ``DEFAULTS``). Writes UTF-8 JSON
    with ``ensure_ascii=False`` and indent 2 to ``settings.json.tmp`` in
    the same folder, then replaces ``path`` with it.
    """
    data = {key: str(values.get(key, DEFAULTS[key])) for key in DEFAULTS}
    text = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = path.parent / (path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
