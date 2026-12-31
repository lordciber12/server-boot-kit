"""ES/EN parity and coverage for the ISO + Identity page strings."""
import os
import re
import unittest

from . import helpers
from server_boot_kit import i18n, i18n_pages

GUI = os.path.join(helpers.SRC, "server_boot_kit", "gui")
FILES = [os.path.join(GUI, n) for n in ("iso_logic.py", "identity_logic.py")] + \
        [os.path.join(GUI, "pages", n) for n in ("iso.py", "identity.py")]


class PageStringTests(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        self.assertEqual(set(i18n_pages.EN), set(i18n_pages.ES))
        fmt = re.compile(r"\{(\w+)\}")
        for k in i18n_pages.EN:
            self.assertEqual(set(fmt.findall(i18n_pages.EN[k])), set(fmt.findall(i18n_pages.ES[k])), k)
            self.assertTrue(i18n_pages.EN[k].strip() and i18n_pages.ES[k].strip(), k)

    def test_merged_into_global_tables_without_clobbering(self):
        for lang, table in (("en", i18n_pages.EN), ("es", i18n_pages.ES)):
            for k, val in table.items():
                self.assertEqual(i18n.STRINGS[lang][k], val)
        self.assertEqual(set(i18n.STRINGS["en"]), set(i18n.STRINGS["es"]))

    def test_spanish_is_really_translated(self):
        same = [k for k in i18n_pages.EN if i18n_pages.EN[k] == i18n_pages.ES[k] and k != "gui.iso.progress.unknown"]
        self.assertEqual(same, [])

    def test_every_key_used_by_the_pages_exists(self):
        used, dynamic = set(), set()
        for path in FILES:
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            for key in re.findall(r"""["'](gui\.(?:iso|identity)\.[a-z_.0-9]+)["']""", src):
                (dynamic if key.endswith(".") else used).add(key)
        self.assertGreater(len(used), 30)
        self.assertEqual(used - set(i18n.STRINGS["en"]), set())
        for prefix in dynamic:                                   # e.g. "gui.iso.phase." + phase
            self.assertTrue([k for k in i18n.STRINGS["en"] if k.startswith(prefix)], prefix)
        for phase in ("resolve", "download", "verify"):
            self.assertIn("gui.iso.phase." + phase, i18n.STRINGS["en"])
        for m in ("download", "local"):
            self.assertIn("gui.iso.mode." + m, i18n.STRINGS["en"])
        for m in ("dhcp", "static"):
            self.assertIn("gui.identity." + m, i18n.STRINGS["en"])

    def test_no_unused_page_strings(self):
        text = ""
        for path in FILES:
            with open(path, encoding="utf-8") as fh:
                text += fh.read()
        for key in i18n_pages.EN:
            stem = key.rsplit(".", 1)[0] + "."
            self.assertTrue(key in text or stem in text, "unused: " + key)

    def test_formatting_works_for_parametrised_strings(self):
        self.assertIn("5", i18n.t("gui.identity.err.password_short", "es", n=5))
        self.assertIn("ETA", i18n.t("gui.iso.progress", "en", done="1", total="2", speed="3", eta="4"))


if __name__ == "__main__":
    unittest.main()
