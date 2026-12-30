"""Identity page logic: key paste checking, validation, password hashing, network modes, state commit."""
import unittest

from . import helpers
from server_boot_kit import passwd
from server_boot_kit.gui import identity_logic as L
from server_boot_kit.gui.wizard import WizardController

K1 = helpers.make_key(comment="a@x", seed=1)
K2 = helpers.make_key("ssh-rsa", comment="b@y", seed=2)
PRIV = ("-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmU=\n"
        "-----END OPENSSH PRIVATE KEY-----")


def form(**f):
    c = WizardController(environ={})
    fm = L.IdentityForm(c)
    fm.hostname, fm.username, fm.keys = "srv1", "admin", K1
    for k, val in f.items():
        setattr(fm, k, val)
    return c, fm


class CheckKeysTests(unittest.TestCase):
    def test_empty_and_comments_and_blank_lines(self):
        self.assertEqual(L.check_keys(""), [])
        self.assertEqual(L.check_keys(None), [])
        self.assertEqual(L.check_keys("\n  \n# note\n"), [])

    def test_valid_keys_with_line_numbers(self):
        out = L.check_keys("# mine\n%s\n\n%s\n" % (K1, K2))
        self.assertEqual([(k.number, k.ok) for k in out], [(2, True), (4, True)])
        self.assertEqual(out[0].normalized, K1)

    def test_mixed_good_and_bad(self):
        out = L.check_keys("%s\nssh-ed25519 !!!notbase64\n%s" % (K1, K2))
        self.assertEqual([k.ok for k in out], [True, False, True])
        self.assertEqual(out[1].error.key, "err.ssh.data")
        self.assertEqual(out[1].number, 2)

    def test_private_keys_rejected_with_clear_message(self):
        for text in (PRIV, "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----",
                     "PuTTY-User-Key-File-3: ssh-ed25519\nEncryption: none",
                     K1 + "\n" + PRIV):
            out = L.check_keys(text)
            self.assertEqual(len(out), 1, text)
            self.assertFalse(out[0].ok)
            self.assertEqual(out[0].error.key, "err.ssh.private_key")
            self.assertIn("private", out[0].error.message("en").lower())
            self.assertIn("privada", out[0].error.message("es").lower())

    def test_options_and_unknown_types_rejected(self):
        self.assertFalse(L.check_keys('command="ls" ' + K1)[0].ok)
        self.assertEqual(L.check_keys("ssh-dss AAAA")[0].error.key, "err.ssh.type")

    def test_comment_is_sanitised(self):
        out = L.check_keys(K1.rsplit(" ", 1)[0] + " my laptop; rm -rf")
        self.assertTrue(out[0].ok)
        self.assertNotIn(";", out[0].normalized)
        self.assertNotIn(" laptop", out[0].normalized)


class ValidationTests(unittest.TestCase):
    def test_valid_default(self):
        c, fm = form()
        self.assertEqual(fm.errors(), {})
        self.assertTrue(fm.valid())

    def test_hostname_and_username_errors(self):
        for host in ("", "-bad", "a_b", "x" * 64):
            self.assertIn("hostname", form(hostname=host)[1].errors(), host)
        for user in ("", "Root", "root", "1abc", "a b"):
            self.assertIn("username", form(username=user)[1].errors(), user)

    def test_keys_or_password_required(self):
        c, fm = form(keys="")
        self.assertEqual(fm.errors()["keys"].key, "err.config.no_access")
        c, fm = form(keys="", password="correct horse", password2="correct horse")
        self.assertEqual(fm.errors(), {})

    def test_bad_key_is_reported_even_with_password(self):
        c, fm = form(keys=PRIV, password="correct horse", password2="correct horse")
        self.assertEqual(fm.errors()["keys"].key, "err.ssh.private_key")

    def test_password_rules(self):
        self.assertEqual(form(password="short", password2="short")[1].errors()["password"].key,
                         "gui.identity.err.password_short")
        self.assertEqual(form(password="longenough1", password2="different1")[1].errors()["password2"].key,
                         "gui.identity.err.password_mismatch")
        self.assertEqual(form(password="longenough1")[1].errors()["password2"].key,
                         "gui.identity.err.password_mismatch")
        self.assertEqual(form(password="longenough1", password2="longenough1")[1].errors(), {})

    def test_static_network(self):
        ok = dict(mode="static", address="192.168.1.10/24", gateway="192.168.1.1", dns="1.1.1.1, 8.8.8.8")
        self.assertEqual(form(**ok)[1].errors(), {})
        self.assertEqual(form(**dict(ok, dns=""))[1].errors(), {})
        self.assertIn("address", form(**dict(ok, address="192.168.1.10"))[1].errors())
        self.assertIn("address", form(**dict(ok, address=""))[1].errors())
        self.assertIn("gateway", form(**dict(ok, gateway="10.0.0.1"))[1].errors())      # outside subnet
        self.assertIn("gateway", form(**dict(ok, gateway="nope"))[1].errors())
        self.assertIn("gateway", form(**dict(ok, address="fd00::5/64"))[1].errors())    # family mismatch
        self.assertIn("dns", form(**dict(ok, dns="not-an-ip"))[1].errors())

    def test_dhcp_ignores_static_fields_but_checks_dns(self):
        self.assertEqual(form(mode="dhcp", address="garbage", gateway="garbage")[1].errors(), {})
        self.assertIn("dns", form(mode="dhcp", dns="bad")[1].errors())
        self.assertEqual(form(mode="dhcp", dns="9.9.9.9")[1].errors(), {})

    def test_unknown_mode(self):
        self.assertIn("mode", form(mode="wifi")[1].errors())

    def test_timezone_and_keyboard(self):
        self.assertIn("timezone", form(timezone="Not A/Zone!")[1].errors())
        self.assertIn("keyboard", form(keyboard="")[1].errors())
        self.assertEqual(form(timezone="Europe/Madrid", keyboard="es")[1].errors(), {})

    def test_every_error_has_message_in_both_languages(self):
        c, fm = form(hostname="", username="", keys="x", password="a", mode="static")
        errs = fm.errors()
        self.assertGreaterEqual(len(errs), 4)
        for e in errs.values():
            self.assertTrue(e.message("en") and e.message("es"))
            self.assertNotEqual(e.message("es"), e.key)

    def test_choices_are_valid(self):
        for tz in L.TIMEZONES:
            self.assertEqual(form(timezone=tz)[1].errors(), {}, tz)
        for kb in L.KEYBOARDS:
            self.assertEqual(form(keyboard=kb)[1].errors(), {}, kb)


class ApplyTests(unittest.TestCase):
    def test_apply_writes_normalised_state_and_unlocks_next(self):
        c, fm = form(hostname=" SRV1.Example.COM ", keys="%s\nbad\n%s" % (K1, K2), timezone="Europe/Madrid",
                     keyboard="es")
        errs = fm.apply()
        st = c.state
        self.assertIn("keys", errs)
        self.assertEqual((st.hostname, st.username, st.timezone, st.keyboard),
                         ("srv1.example.com", "admin", "Europe/Madrid", "es"))
        self.assertEqual(st.ssh_keys, [K1, K2])               # only the valid lines
        self.assertFalse(fm.can_advance())                      # the bad line still blocks Next
        fm.keys = K1
        self.assertEqual(fm.apply(), {})
        self.assertEqual(c.issues("identity"), [])
        self.assertTrue(fm.can_advance())

    def test_state_gate_matches_form_validity(self):
        cases = [dict(), dict(hostname=""), dict(keys=""), dict(mode="static"),
                 dict(mode="static", address="10.0.0.5/24", gateway="10.0.0.1"),
                 dict(password="longenough1", password2="x"), dict(timezone="?"), dict(keyboard="")]
        for extra in cases:
            c, fm = form(**extra)
            fm.apply()
            self.assertEqual(not fm.errors(), fm.can_advance(), extra)

    def test_password_is_stored_only_as_verifiable_sha512_hash(self):
        c, fm = form(password="correct horse 9", password2="correct horse 9")
        fm.apply()
        h = c.state.password_hash
        self.assertTrue(h.startswith("$6$"))
        self.assertTrue(passwd.verify("correct horse 9", h))
        self.assertNotIn("correct horse", repr(vars(c.state)))
        self.assertNotIn("correct horse", repr(c.state))

    def test_hash_not_recomputed_while_password_unchanged(self):
        c, fm = form(password="correct horse 9", password2="correct horse 9")
        fm.apply()
        first = c.state.password_hash
        fm.apply()
        self.assertEqual(c.state.password_hash, first)
        fm.password = fm.password2 = "another one 77"
        fm.apply()
        self.assertNotEqual(c.state.password_hash, first)
        self.assertTrue(passwd.verify("another one 77", c.state.password_hash))

    def test_half_typed_or_mismatched_password_leaves_no_hash(self):
        c, fm = form(password="correct horse 9", password2="correct horse 9")
        fm.apply()
        fm.password2 = "oops"
        fm.apply()
        self.assertEqual(c.state.password_hash, "")

    def test_emptying_the_fields_drops_the_hash(self):
        c, fm = form(password="correct horse 9", password2="correct horse 9")
        fm.apply()
        fm.password = fm.password2 = ""
        fm.apply()
        self.assertEqual(c.state.password_hash, "")

    def test_saved_hash_survives_a_rebuild_and_can_be_removed(self):
        c, fm = form(password="correct horse 9", password2="correct horse 9")
        fm.apply()
        h = c.state.password_hash
        fm2 = L.IdentityForm(c)                       # e.g. language switch rebuilds the page
        self.assertEqual((fm2.hostname, fm2.keys, fm2.password), ("srv1", K1, ""))
        self.assertTrue(fm2.has_hash)
        fm2.keys = ""
        self.assertEqual(fm2.errors(), {})            # the saved hash is enough access
        fm2.apply()
        self.assertEqual(c.state.password_hash, h)
        fm2.clear_password()
        self.assertEqual((c.state.password_hash, fm2.has_hash), ("", False))
        self.assertIn("keys", fm2.errors())

    def test_password_never_in_state_or_wizard_fields(self):
        c, fm = form(password="Sup3rSecretPw", password2="Sup3rSecretPw")
        fm.apply()
        for name, value in vars(c.state).items():
            self.assertNotIn("Sup3rSecretPw", str(value), name)

    def test_static_network_committed(self):
        c, fm = form(mode="static", address="10.0.0.5/24", gateway="10.0.0.1", dns="1.1.1.1")
        self.assertEqual(fm.apply(), {})
        st = c.state
        self.assertEqual((st.network_mode, st.address, st.gateway, st.dns),
                         ("static", "10.0.0.5/24", "10.0.0.1", "1.1.1.1"))
        self.assertEqual(c.issues("identity"), [])

    def test_form_prefills_from_state(self):
        c = WizardController(environ={})
        c.update(hostname="h", username="u", ssh_keys=[K1, K2], network_mode="static", address="10.0.0.5/24",
                 gateway="10.0.0.1", dns="1.1.1.1", timezone="Asia/Tokyo", keyboard="us")
        fm = L.IdentityForm(c)
        self.assertEqual(fm.keys.splitlines(), [K1, K2])
        self.assertEqual((fm.mode, fm.timezone, fm.address), ("static", "Asia/Tokyo", "10.0.0.5/24"))
        self.assertEqual(fm.errors(), {})


if __name__ == "__main__":
    unittest.main()
