"""Dark tkinter wizard. tkinter is imported lazily: `import game_iso_installer.gui` never needs a display."""
from __future__ import annotations


def run() -> int:
    """Open the wizard. Raises ImportError if tkinter is not installed."""
    from .app import App
    App().mainloop()
    return 0
