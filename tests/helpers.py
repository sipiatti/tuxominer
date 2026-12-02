"""Shared helpers: headless SDL and a throw-away data directory."""
import os
import shutil
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"


class TempData:
    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="tuxominer-test-")
        self.old = os.environ.get("TUXOMINER_DATA_DIR")
        os.environ["TUXOMINER_DATA_DIR"] = self.dir
        return self.dir

    def __exit__(self, *exc):
        if self.old is None:
            os.environ.pop("TUXOMINER_DATA_DIR", None)
        else:
            os.environ["TUXOMINER_DATA_DIR"] = self.old
        shutil.rmtree(self.dir, ignore_errors=True)
