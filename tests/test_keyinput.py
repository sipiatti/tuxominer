import unittest

import tests.helpers  # noqa: F401
import pygame

from tuxominer.keyinput import is_key, letter


def ev(key=0, uni="", scancode=None, type_=pygame.KEYDOWN):
    d = {"key": key, "unicode": uni, "mod": 0}
    if scancode is not None:
        d["scancode"] = scancode
    return pygame.event.Event(type_, d)


class KeyInputTest(unittest.TestCase):
    def test_normal_keys(self):
        self.assertTrue(is_key(ev(pygame.K_f, "f"), pygame.K_f, "fF"))
        self.assertEqual(letter(ev(pygame.K_d, "d")), "d")

    def test_ibus_style_events(self):
        """IBus on Linux Mint: key == 0, the character only in unicode."""
        self.assertTrue(is_key(ev(0, "f"), pygame.K_f, "fF"))
        self.assertTrue(is_key(ev(0, "B"), pygame.K_b, "bB"))
        for ch in "fdbhpms":
            self.assertEqual(letter(ev(0, ch)), ch)
            self.assertEqual(letter(ev(0, ch.upper())), ch)

    def test_scancode_fallback(self):
        sc = getattr(pygame, "KSCAN_F", None)
        if sc is None:
            self.skipTest("pygame without KSCAN constants")
        self.assertTrue(is_key(ev(0, "", sc), pygame.K_f, "f"))
        self.assertEqual(letter(ev(0, "", sc)), "f")
        # a real key code wins over the scancode (other layouts)
        self.assertEqual(letter(ev(pygame.K_q, "q", sc)), "q")

    def test_non_letters(self):
        self.assertEqual(letter(ev(pygame.K_UP)), "")
        self.assertEqual(letter(ev(0, "ő")), "")
        self.assertFalse(is_key(ev(pygame.K_f, "f", type_=pygame.KEYUP), pygame.K_f, "f"))


if __name__ == "__main__":
    unittest.main()
