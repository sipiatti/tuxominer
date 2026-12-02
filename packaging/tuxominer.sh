#!/usr/bin/python3
"""Launcher installed as /usr/bin/tuxominer by the Debian package."""
import sys

sys.path.insert(0, "/usr/share/tuxominer")

from tuxominer.app import main  # noqa: E402

sys.exit(main())
