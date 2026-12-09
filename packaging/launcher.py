"""Entry point for the PyInstaller bundle of YouDemall Offline."""

import sys

from udemy_downloader.gui.unblock import unblock_bundle

if __name__ == "__main__":
    unblock_bundle()
    from udemy_downloader.gui.app import main

    sys.exit(main())
