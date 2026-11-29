"""Entry point of the packaged BirdCull.exe (and: python BirdCullApp.py)."""
import birdcull.gui  # noqa: F401  (must be imported before PySide6, see birdcull/gui/__init__.py)
from birdcull.gui.app import main

if __name__ == "__main__":
    main()
