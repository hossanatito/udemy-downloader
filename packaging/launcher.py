"""Entry point for the PyInstaller bundle of YouDemall Offline."""

import sys

from udemy_downloader.gui.app import main

if __name__ == "__main__":
    sys.exit(main())
