"""ES/EN parity and coverage for the Write page strings."""
import os
import re
import unittest

from . import helpers
from server_boot_kit import i18n, i18n_write as WS
from server_boot_kit.gui import write_logic

GUI = os.path.join(helpers.SRC, "server_boot_kit", "gui")
FILES = [os.path.join(GUI, "write_logic.py"), os.path.join(GUI, "pages", "write.py")]
FMT = re.compile(r"\{(\w+)\}")


def source():
    text = ""
    for path in FILES:
        with open(path, encoding="utf-8") as fh:
            text += fh.read()
    return text


class WriteStringTests(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        self.assertEqual(set(WS.EN), set(WS.ES))
        for k in WS.EN:
            self.assertEqual(set(FMT.findall(WS.EN[k])), set(FMT.findall(WS.ES[k])), k)
            self.assertTrue(WS.EN[k].strip() and WS.ES[k].strip(), k)

    def test_merged_and_global_parity(self):
        for lang, table in (("en", WS.EN), ("es", WS.ES)):
            for k, val in table.items():
                self.assertEqual(i18n.STRINGS[lang][k], val)
        self.assertEqual(set(i18n.STRINGS["en"]), set(i18n.STRINGS["es"]))

    def test_spanish_is_really_translated(self):
        same = [k for k in WS.EN if WS.EN[k] == WS.ES[k] and k not in ("gui.write.log.step", "gui.write.log.cmd")]
        self.assertEqual(same, [])

    def test_every_key_used_by_the_code_exists_and_every_string_is_used(self):
        text = source()
        used = set(re.findall(r"""["'](gui\.write\.[a-z_.0-9%]+)["']""", text))
        patterns = [re.compile("^" + re.escape(u).replace("%s", "[a-z]+").replace("%d", "[0-9]+") + "$")
                    for u in used if "%" in u]
        static = set(u for u in used if "%" not in u)
        self.assertEqual(static - set(WS.EN), set())
        for pat in patterns:
            self.assertTrue([k for k in WS.EN if pat.match(k)], pat.pattern)
        for key in WS.EN:
            self.assertTrue(key in static or any(p.match(key) for p in patterns), "unused: " + key)

    def test_boot_steps_constant_matches_strings(self):
        for n in range(1, write_logic.BOOT_STEPS + 1):
            self.assertIn("gui.write.boot.%d" % n, WS.EN)
        self.assertNotIn("gui.write.boot.%d" % (write_logic.BOOT_STEPS + 1), WS.EN)

    def test_simulation_statement_is_unmistakable_in_both_languages(self):
        self.assertIn("ONLY A SIMULATION", WS.EN["gui.write.done.sim.banner"])
        self.assertIn("NOT", WS.EN["gui.write.done.sim.banner"])
        self.assertIn("SOLO UNA SIMULACIÓN", WS.ES["gui.write.done.sim.banner"])
        self.assertIn("NO se escribió", WS.ES["gui.write.done.sim.banner"])

    def test_formatting(self):
        for lang in ("en", "es"):
            self.assertIn("/dev/sdb", i18n.t("gui.write.mode.real", lang, device="/dev/sdb"))
            self.assertIn("3", i18n.t("gui.write.progress", lang, n=3, total=9, step="x"))


if __name__ == "__main__":
    unittest.main()
