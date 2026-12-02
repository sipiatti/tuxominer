import re
import unittest

from tuxominer import i18n


class I18nTest(unittest.TestCase):
    def test_pairs_complete_and_placeholders_match(self):
        for key, pair in i18n.S.items():
            self.assertEqual(len(pair), 2, key)
            hu, en = pair
            self.assertTrue(hu.strip() and en.strip(), key)
            self.assertEqual(sorted(re.findall(r"{(\w+)}", hu)), sorted(re.findall(r"{(\w+)}", en)), key)

    def test_switch(self):
        try:
            i18n.set_lang("en")
            self.assertEqual(i18n.tr("quit"), "Quit")
            i18n.set_lang("xx")
            self.assertEqual(i18n.get_lang(), "hu")
            self.assertEqual(i18n.tr("quit"), "Kilépés")
            self.assertEqual(i18n.tr("hud_level", n=3), "3. szint")
            self.assertEqual(i18n.tr("no_such_key"), "no_such_key")
        finally:
            i18n.set_lang("hu")

    def test_all_used_keys_exist(self):
        from pathlib import Path
        src = (Path(i18n.__file__).parent / "app.py").read_text(encoding="utf-8")
        used = set(re.findall(r'tr\("(\w+)"', src))
        missing = used - set(i18n.S)
        self.assertFalse(missing, missing)


if __name__ == "__main__":
    unittest.main()
