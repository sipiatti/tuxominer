import unittest

import tests.helpers  # noqa: F401
from tuxominer.audio import MUSIC_TRACKS, SOUND_NAMES, Audio
from tuxominer.resources import ASSETS


class AudioTest(unittest.TestCase):
    def test_assets_exist(self):
        for n in SOUND_NAMES:
            self.assertTrue((ASSETS / "sounds" / f"{n}.wav").is_file(), n)
        for rel in MUSIC_TRACKS.values():
            self.assertTrue((ASSETS / rel).is_file(), rel)

    def test_silent_fallback(self):
        settings = {}
        a = Audio(settings, enable=False)
        self.assertFalse(a.available)
        a.play("boom")
        a.play_music("game")
        a.update(0.1)
        a.toggle_music()
        self.assertTrue(settings["music_muted"])
        a.toggle_sfx()
        self.assertTrue(settings["sfx_muted"])
        a.set_music_volume(3)
        self.assertEqual(settings["music_volume"], 1.0)
        a.shutdown()


if __name__ == "__main__":
    unittest.main()
