"""Field tips and output file name for the recorder (R15).

Pure logic: no tkinter, no files, no printing. Form values travel as
``dict[str, str]`` (tkinter variables as text; checkboxes "0"/"1").
Tip texts are part of the API: do not rephrase them.
"""

from collections.abc import Mapping

from common.format import max_chips_per_universe, zip_base_name
from recorder.core.fields import NAME_KEYS, universe_hint, validate_form

FIELD_TIPS: dict[str, str] = {
    "installation_name": "Latin letters, up to 40; part of the file name",
    "chips_tag": "Latin letters",
    "chips": "Total chips of the installation",
    "sequence_name": "Latin letters, up to 40; part of the file name",
    "sequence_version": "1..9999; part of the file name",
    "duration_s": "Seconds of the entire animation, 0 = manual stop",
    "part_seconds": "Seconds of animation per slice file",
    "developer_notes": "Optional, Latin letters",
    "fps": "Frames per second, 1..60",
    "start_universe": "First universe",
    "start_channel": "1..509, the same in every universe",
    "chips_per_universe": "0 = auto",
    "ip": "0.0.0.0 = all network cards",
    "port": "Art-Net uses 6454",
    "skip_frames": "Frames dropped at the start",
    "patch_csv": "Optional: the lighting patch fills the mapping",
}


def output_file_name(values: Mapping[str, str]) -> str:
    """Output zip file name, or "" when a file-name field is invalid.

    Errors of other fields do not matter.
    """
    errors = validate_form(values)
    if any(key in errors for key in (*NAME_KEYS, "sequence_version")):
        return ""
    return (
        zip_base_name(
            values["installation_name"],
            values["sequence_name"],
            int(values["sequence_version"]),
        )
        + ".zip"
    )


def field_tip(key: str, values: Mapping[str, str]) -> str:
    """Tip text for one form field; "" for a field without a tip.

    start_universe appends the N.S.U hint; chips_per_universe "0"
    shows the automatic value for the current start channel.
    """
    tip = FIELD_TIPS.get(key, "")
    if key == "start_universe":
        text = values.get("start_universe", "")
        hint = universe_hint(text)
        if hint:
            return f"{tip}: {hint} (U{int(text)})"
        return tip
    if key == "chips_per_universe" and values.get("chips_per_universe", "") == "0":
        channel = values.get("start_channel", "")
        if channel.isascii() and channel.isdigit() and 1 <= int(channel) <= 509:
            return f"{tip} (now {max_chips_per_universe(int(channel))})"
    return tip