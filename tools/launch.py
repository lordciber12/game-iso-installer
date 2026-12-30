"""Entry point for PyInstaller (absolute imports, no -m needed). Opens the GUI when run with no arguments."""
import sys

from game_iso_installer.cli import main

if __name__ == "__main__":
    args = sys.argv[1:]
    sys.exit(main(args if args else ["gui"]))
