import os
import re
import unittest

from . import helpers
from server_boot_kit import i18n


class I18nTests(unittest.TestCase):
    def test_same_keys_in_both_languages(self):
        en, es = set(i18n.STRINGS["en"]), set(i18n.STRINGS["es"])
        self.assertEqual(en - es, set(), "missing in es")
        self.assertEqual(es - en, set(), "missing in en")

    def test_no_empty_strings(self):
        for lang in i18n.LANGS:
            for k, val in i18n.STRINGS[lang].items():
                self.assertTrue(val.strip(), (lang, k))

    def test_placeholders_match(self):
        fmt = re.compile(r"\{(\w+)\}")
        for k in i18n.STRINGS["en"]:
            self.assertEqual(set(fmt.findall(i18n.STRINGS["en"][k])),
                             set(fmt.findall(i18n.STRINGS["es"][k])), k)

    def test_every_key_used_in_source_exists(self):
        src = os.path.join(helpers.SRC, "server_boot_kit")
        used = set()
        for name in os.listdir(src):
            if name.endswith(".py") and name != "i18n.py":
                with open(os.path.join(src, name), encoding="utf-8") as fh:
                    used |= set(re.findall(r"""["']((?:err|cli|app)\.[a-z_.]+)["']""", fh.read()))
        self.assertTrue(used)
        self.assertEqual(used - set(i18n.STRINGS["en"]), set())

    def test_t_translates_and_falls_back(self):
        self.assertIn("Server Boot Kit 1", i18n.t("cli.version", "en", version="1"))
        self.assertIn("Escrito", i18n.t("cli.generate.wrote", "es", path="x"))
        self.assertEqual(i18n.t("cli.version", "xx", version="2"), "Server Boot Kit 2")
        self.assertEqual(i18n.t("no.such.key"), "no.such.key")

    def test_step_1b_messages_exist_in_both_languages(self):
        for key in ("err.device.system", "err.device.fixed", "err.priv.root", "err.priv.admin",
                    "err.download.host_not_allowed", "err.verify.mismatch", "err.iso.fat32_limit",
                    "cli.confirm.prompt", "cli.write.plan_only", "cli.verify.signature_bad"):
            for lang in i18n.LANGS:
                self.assertIn(key, i18n.STRINGS[lang], (lang, key))
        self.assertNotEqual(i18n.STRINGS["en"]["err.priv.root"], i18n.STRINGS["es"]["err.priv.root"])

    def test_every_device_reason_key_is_translated_with_device_placeholder(self):
        from server_boot_kit.devices import Device
        for kw in ({"system_reasons": ["x"]}, {"size": 0}, {"read_only": True}, {}):
            d = Device("/dev/sdx", "linux", **dict({"size": 5}, **kw))
            reason = d.eligibility().reason
            for lang in i18n.LANGS:
                self.assertIn("/dev/sdx", i18n.t(reason, lang, device="/dev/sdx"), (lang, reason))

    def test_validation_error_messages_localised(self):
        from server_boot_kit.validate import validate_hostname, ValidationError
        with self.assertRaises(ValidationError) as cm:
            validate_hostname("-bad")
        self.assertIn("hostname", cm.exception.message("en").lower())
        self.assertIn("host", cm.exception.message("es").lower())


if __name__ == "__main__":
    unittest.main()
