"""Review page logic (masking, highlighting, summary cards, unattended opt-in).  Headless."""
import unittest

from . import helpers
from server_boot_kit import verify
from server_boot_kit.gui import review_logic as R
from server_boot_kit.gui.wizard import WizardController, WizardState
from server_boot_kit.validate import ValidationError

HASH = "$6$saltsalt$" + "Ab3./" * 17
KEY = helpers.make_key(comment="tony@laptop")
KEY2 = helpers.make_key("ssh-rsa", comment="second", seed=7)


def state(distro="ubuntu", **kw):
    base = dict(distro=distro, hostname="web01", username="tony", ssh_keys=[KEY], password_hash=HASH,
                timezone="Europe/Madrid", keyboard="es", iso_path="/tmp/x.iso", iso_verified=True,
                iso_check=verify.CHECKSUM_VERIFIED)
    base.update(kw)
    return WizardState(**base)


class MaskTests(unittest.TestCase):
    def test_shorten_key_keeps_type_comment_and_ends(self):
        out = R.shorten_key(KEY)
        blob = KEY.split()[1]
        self.assertTrue(out.startswith("ssh-ed25519 " + blob[:8] + "..." + blob[-6:]))
        self.assertTrue(out.endswith(" tony@laptop"))
        self.assertNotIn(blob, out)

    def test_shorten_key_without_comment_and_garbage(self):
        self.assertNotIn(KEY.split()[1], R.shorten_key(KEY.rsplit(" ", 1)[0]))
        self.assertEqual(R.shorten_key("nonsense"), "nonsense")
        self.assertEqual(R.shorten_key(""), "")

    def test_mask_hash_variants(self):
        for h in ("$6$abc$" + "x" * 80, "$5$abc$" + "y" * 40, "$y$j9T$abc$" + "z" * 40):
            out = R.mask_hash("pw: " + h + " end")
            self.assertNotIn(h[5:], out)
            self.assertIn(R.MASK, out)
            self.assertTrue(out.endswith(" end"))

    def test_mask_secrets_exact_values_and_shapes(self):
        text = 'passwd: "%s"\nkeys:\n  - "%s"\n  - %s\n' % (HASH, KEY, KEY2)
        out = R.mask_secrets(text, HASH, [KEY, KEY2])
        for secret in (HASH, KEY.split()[1], KEY2.split()[1], HASH.split("$")[3]):
            self.assertNotIn(secret, out)
        # a key the state does not know about is still shortened by shape
        other = helpers.make_key(comment="x", seed=99)
        self.assertNotIn(other.split()[1], R.mask_secrets("k " + other, "", []))

    def test_no_secret_in_display_text_for_every_distro(self):
        for distro in ("ubuntu", "debian", "rocky", "almalinux"):
            st = state(distro, ssh_keys=[KEY, KEY2])
            shown = R.display_text(st)
            real = "\n".join(R.answer_files(st).values())
            self.assertIn(HASH, real, distro)                  # the real files do carry the secrets ...
            self.assertIn(KEY.split()[1], real, distro)
            for secret in (HASH, HASH.split("$")[3], KEY.split()[1], KEY2.split()[1]):
                self.assertNotIn(secret, shown, distro)        # ... the displayed text never does
            self.assertIn(R.MASK, shown, distro)
            self.assertIn("web01", shown, distro)

    def test_display_text_names_every_file(self):
        self.assertIn("# ==== nocloud/user-data ====", R.display_text(state()))
        self.assertIn("# ==== nocloud/meta-data ====", R.display_text(state()))
        self.assertIn("# ==== preseed.cfg ====", R.display_text(state("debian")))
        self.assertIn("# ==== ks.cfg ====", R.display_text(state("rocky")))

    def test_without_password_there_is_nothing_to_mask_but_keys_still_shortened(self):
        st = state(password_hash="")
        shown = R.display_text(st)
        self.assertNotIn(KEY.split()[1], shown)
        self.assertNotIn("$6$", shown)

    def test_masking_is_applied_to_a_copy(self):
        st = state()
        R.display_text(st)
        self.assertEqual(st.password_hash, HASH)
        self.assertEqual(st.ssh_keys, [KEY])


class ConfigTests(unittest.TestCase):
    def test_static_network_reaches_the_answer_file(self):
        st = state(network_mode="static", address="192.168.1.20/24", gateway="192.168.1.1", dns="1.1.1.1")
        self.assertIn("192.168.1.20/24", R.display_text(st))

    def test_unattended_default_asks_and_flag_changes_output(self):
        asks = R.display_text(state("rocky"))
        auto = R.display_text(state("rocky", fully_unattended=True))
        self.assertNotEqual(asks, auto)
        self.assertIn("asks before erasing", asks.lower())

    def test_invalid_state_raises_and_controller_reports_it(self):
        st = state(hostname="")
        with self.assertRaises(ValidationError):
            R.display_text(st)
        text, err = R.ReviewController(WizardController(st, environ={})).render()
        self.assertEqual(text, "")
        self.assertIsInstance(err, ValidationError)


class HighlightTests(unittest.TestCase):
    def tags(self, text):
        return [(tag, text.split("\n")[n - 1][a:b]) for tag, n, a, b in R.highlight(text)]

    def test_yaml(self):
        got = self.tags('#cloud-config\nautoinstall:\n  version: 1\n  locale: "en_US.UTF-8"\n  passwd: "$6$********"')
        self.assertIn(("comment", "#cloud-config"), got)
        self.assertIn(("key", "autoinstall"), got)
        self.assertIn(("key", "version"), got)
        self.assertIn(("number", "1"), got)
        self.assertIn(("string", '"en_US.UTF-8"'), got)
        self.assertIn(("mask", "$6$********"), got)

    def test_preseed_and_kickstart(self):
        got = self.tags("d-i netcfg/get_hostname string web01\n%post\nuser --name=tony\n%end")
        self.assertIn(("section", "d-i"), got)
        self.assertIn(("key", "netcfg/get_hostname"), got)
        self.assertIn(("section", "%post"), got)
        self.assertIn(("key", "user"), got)

    def test_tokens_stay_inside_their_line_and_do_not_overlap(self):
        for distro in ("ubuntu", "debian", "rocky"):
            text = R.display_text(state(distro))
            lines = text.split("\n")
            per_line = {}
            for tag, n, a, b in R.highlight(text):
                self.assertIn(tag, R.TAGS)
                self.assertTrue(0 <= a < b <= len(lines[n - 1]), (tag, n, a, b))
                for a2, b2 in per_line.setdefault(n, []):
                    self.assertTrue(b <= a2 or b2 <= a, (distro, n, a, b))
                per_line[n].append((a, b))


class CardTests(unittest.TestCase):
    def cards(self, st):
        return dict((c.key, c) for c in R.summary_cards(st))

    def test_four_cards_with_distro_host_user_network(self):
        c = self.cards(state())
        self.assertEqual(list(c), ["distro", "iso", "identity", "network"])
        self.assertEqual(c["distro"].lines, [("gui.welcome.ubuntu.name", {})])
        flat = str(c["identity"].lines)
        self.assertIn("web01", flat)
        self.assertIn("tony", flat)
        self.assertEqual(c["network"].lines, [("gui.review.net.dhcp", {})])

    def test_static_network_card(self):
        c = self.cards(state(network_mode="static", address="10.0.0.5/24", gateway="10.0.0.1", dns="9.9.9.9"))
        self.assertIn("10.0.0.5/24", str(c["network"].lines))
        self.assertIn("9.9.9.9", str(c["network"].lines))

    def test_iso_states(self):
        self.assertEqual(R.iso_state(state(iso_check=verify.SIGNATURE_VERIFIED)), ("ok", "gui.review.iso.signature"))
        self.assertEqual(R.iso_state(state()), ("ok", "gui.review.iso.checksum"))
        self.assertEqual(R.iso_state(state(iso_verified=False, iso_unverified_ok=True))[0], "error")
        self.assertEqual(R.iso_state(state(iso_verified=False)), ("error", "gui.review.iso.unverified"))
        self.assertIn("x.iso", str(self.cards(state(iso_path="C:\\isos\\x.iso"))["iso"].lines))

    def test_access_counts(self):
        c = self.cards(state(ssh_keys=[KEY, KEY2], password_hash=""))
        self.assertIn("'keys': 2", str(c["identity"].lines))
        self.assertIn("'pw': 'no'", str(c["identity"].lines))


class UnattendedTests(unittest.TestCase):
    def setUp(self):
        self.ctl = WizardController(state(), environ={})
        self.rc = R.ReviewController(self.ctl)

    def test_default_is_off_and_review_passes(self):
        self.assertFalse(self.ctl.state.fully_unattended)
        self.assertFalse(self.ctl.state.unattended_ack)
        self.assertEqual(self.ctl.issues("review"), [])

    def test_on_needs_the_acknowledgement(self):
        self.rc.set_unattended(True)
        self.assertEqual([i.field for i in self.ctl.issues("review")], ["unattended_ack"])
        self.rc.set_ack(True)
        self.assertEqual(self.ctl.issues("review"), [])

    def test_off_again_drops_the_ack_and_toggling_resets_it(self):
        self.rc.set_unattended(True)
        self.rc.set_ack(True)
        self.rc.set_unattended(False)
        self.assertFalse(self.ctl.state.unattended_ack)
        self.rc.set_unattended(True)
        self.assertFalse(self.ctl.state.unattended_ack)

    def test_ack_is_ignored_while_unattended_is_off(self):
        self.rc.set_ack(True)
        self.assertFalse(self.ctl.state.unattended_ack)


if __name__ == "__main__":
    unittest.main()
