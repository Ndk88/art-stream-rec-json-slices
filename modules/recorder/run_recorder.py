"""Entry point: open the recorder window (R09).

Run from the repository root:  python modules/recorder/run_recorder.py
"""

import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from recorder.core.settings import SETTINGS_FILE
from recorder.ui.app import RecorderApp


def main() -> int:
    """Create the Tk root, open the app and run the main loop."""
    root = tk.Tk()
    app = RecorderApp(root, Path(__file__).resolve().parent / SETTINGS_FILE)
    try:
        root.mainloop()
    except KeyboardInterrupt:  # Ctrl+C in the terminal: close like the window's X button
        app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
