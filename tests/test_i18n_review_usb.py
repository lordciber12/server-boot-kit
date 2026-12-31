"""ES/EN parity and coverage for the Review + USB page strings."""
import os
import re
import unittest

from . import helpers
from server_boot_kit import i18n, i18n_review_usb as RU

GUI = os.path.join(helpers.SRC, "server_boot_kit", "gui")
FILES = [os.path.join(GUI, "review_logic.py"), os.path.join(GUI, "usb_logic.py"),
         os.path.join(GUI, "pages", "review.py"), os.path.join(GUI, "pages", "usb.py")]
FMT = re.compile(r"\{(\w+)\}")


def source():
    text = ""
    for path in FILES:
        with open(path, encoding="utf-8") as fh:
            text += fh.read()
    return text


class ReviewUsbStringTests(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        self.assertEqual(set(RU.EN), set(RU.ES))
        for k in RU.EN:
            self.assertEqual(set(FMT.findall(RU.EN[k])), set(FMT.findall(RU.ES[k])), k)
            self.assertTrue(RU.EN[k].strip() and RU.ES[k].strip(), k)

    def test_merged_without_clobbering_and_global_parity(self):
        for lang, table in (("en", RU.EN), ("es", RU.ES)):
            for k, val in table.items():
                self.assertEqual(i18n.STRINGS[lang][k], val)
        self.assertEqual(set(i18n.STRINGS["en"]), set(i18n.STRINGS["es"]))

    def test_spanish_is_really_translated(self):
        same = [k for k in RU.EN if RU.EN[k] == RU.ES[k] and k not in ("gui.review.card.iso", "gui.review.net.dhcp", "gui.review.net.dns")]
        self.assertEqual(same, [])

    def test_every_key_used_by_the_code_exists(self):
        used = set(re.findall(r"""["'](gui\.(?:review|usb)\.[a-z_.0-9]+)["']""", source()))
        self.assertGreater(len(used), 25)
        static = set(k for k in used if not k.endswith("."))
        self.assertEqual(static - set(i18n.STRINGS["en"]), set())
        for prefix in used - static:                         # "gui.review.card." + name, "gui.usb.sim." + key
            self.assertTrue([k for k in i18n.STRINGS["en"] if k.startswith(prefix)], prefix)

    def test_no_unused_strings(self):
        text = source()
        for key in RU.EN:
            stem = key.rsplit(".", 1)[0] + "."
            self.assertTrue(key in text or stem in text, "unused: " + key)

    def test_dynamic_keys_all_exist(self):
        for n in ("distro", "iso", "identity", "network"):
            self.assertIn("gui.review.card." + n, RU.EN)
        for k in ("on", "off", "locked"):
            self.assertIn("gui.usb.sim." + k, RU.EN)

    def test_formatting(self):
        for lang in ("en", "es"):
            self.assertIn("/dev/sdb", i18n.t("gui.usb.selected", lang, id="/dev/sdb"))
            self.assertIn("2", i18n.t("gui.usb.hidden", lang, n=2))
            self.assertIn("10.0.0.5/24", i18n.t("gui.review.net.static", lang, address="10.0.0.5/24", gateway="10.0.0.1"))
            self.assertIn("x", i18n.t("gui.usb.modal.detail", lang, device="d", size="s", model="x"))


if __name__ == "__main__":
    unittest.main()
