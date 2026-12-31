import dataclasses
import unittest

from . import helpers
from server_boot_kit.gui import wizard as W
from server_boot_kit.gui.wizard import STEPS, WizardController, WizardState, WriteProgress

KEY = helpers.make_key()
HASH = "$6$saltsalt$abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789./abcdefghijklmnopqrstuv"


def ctl(env=None, **fields):
    c = WizardController(environ={} if env is None else env)
    if fields:
        c.update(**fields)
    return c


def fields_for(step):
    """Valid fields for every step up to and including ``step``."""
    f = dict(distro="ubuntu", iso_path="/tmp/x.iso", iso_verified=True,
             hostname="srv1", username="admin", ssh_keys=[KEY])
    if step in ("usb", "write", "done"):
        f.update(device="/dev/sdb", device_confirm_text="/dev/sdb")
    return f


def at(step, env=None, **extra):
    c = ctl(env)
    c.update(**dict(fields_for(step), **extra))
    for s in STEPS[:STEPS.index(step)]:
        if s == "write":
            c.begin_write(2)
            c.write_step_done()
            c.write_step_done()
        assert c.next(), "could not leave %s: %r" % (s, c.issues())
    assert c.step == step
    return c


class StateTests(unittest.TestCase):
    def test_defaults(self):
        st = WizardState()
        self.assertTrue(st.simulation)
        self.assertEqual(st.network_mode, "dhcp")
        self.assertFalse(st.fully_unattended)
        self.assertFalse(st.iso_verified)
        self.assertEqual(st.ssh_keys, [])

    def test_state_instances_do_not_share_lists(self):
        a, b = WizardState(), WizardState()
        a.ssh_keys.append("x")
        self.assertEqual(b.ssh_keys, [])

    def test_steps_order(self):
        self.assertEqual(STEPS, ("welcome", "iso", "identity", "review", "usb", "write", "done"))

    def test_update_rejects_unknown_field(self):
        with self.assertRaises(AttributeError):
            ctl().update(nope=1)


class SimulationLockTests(unittest.TestCase):
    def test_default_simulation_on_and_unlocked(self):
        c = ctl()
        self.assertTrue(c.state.simulation)
        self.assertFalse(c.simulation_locked)

    def test_can_turn_off_when_not_locked(self):
        c = ctl()
        self.assertFalse(c.set_simulation(False))
        self.assertFalse(c.state.simulation)
        self.assertTrue(c.set_simulation(True))

    def test_env_locks_on(self):
        c = ctl({"SERVER_BOOT_KIT_SIMULATE": "1"})
        self.assertTrue(c.simulation_locked)
        self.assertTrue(c.set_simulation(False))
        self.assertTrue(c.state.simulation)

    def test_env_lock_beats_initial_state_and_update(self):
        c = WizardController(WizardState(simulation=False), environ={"SERVER_BOOT_KIT_SIMULATE": "1"})
        self.assertTrue(c.state.simulation)
        c.update(simulation=False)
        self.assertTrue(c.state.simulation)

    def test_other_env_values_do_not_lock(self):
        for val in ("0", "", "true", "yes"):
            c = ctl({"SERVER_BOOT_KIT_SIMULATE": val})
            self.assertFalse(c.simulation_locked, val)
            self.assertFalse(c.set_simulation(False), val)

    def test_real_environ_is_read_when_none_given(self):
        import os
        old = os.environ.get("SERVER_BOOT_KIT_SIMULATE")
        os.environ["SERVER_BOOT_KIT_SIMULATE"] = "1"
        try:
            c = WizardController()
            c.state.simulation = False
            self.assertTrue(c.set_simulation(False))
        finally:
            if old is None:
                del os.environ["SERVER_BOOT_KIT_SIMULATE"]
            else:
                os.environ["SERVER_BOOT_KIT_SIMULATE"] = old


class GatingTests(unittest.TestCase):
    def test_welcome_needs_a_known_distro(self):
        c = ctl()
        self.assertFalse(c.can_next())
        self.assertEqual([i.key for i in c.issues()], ["gui.err.distro_required"])
        self.assertFalse(c.next())
        c.update(distro="nope")
        self.assertEqual([i.key for i in c.issues()], ["err.distro.unknown"])
        c.update(distro="rocky")
        self.assertTrue(c.can_next())

    def test_iso_requires_distro_path_and_verification(self):
        c = ctl()
        c.update(distro="ubuntu")
        c.next()
        c.update(distro="")
        self.assertEqual(c.step, "iso")
        self.assertFalse(c.can_next())
        self.assertEqual([i.field for i in c.issues()], ["distro", "iso_path"])
        c.update(distro="debian")
        self.assertFalse(c.can_next())
        c.update(iso_path="/x.iso")
        self.assertEqual([i.key for i in c.issues()], ["gui.err.iso_unverified"])
        c.update(iso_verified=True)
        self.assertTrue(c.can_next())

    def test_unknown_distro_rejected(self):
        c = at("iso")
        c.update(distro="windows")
        self.assertEqual(c.issues()[0].key, "err.distro.unknown")
        self.assertFalse(c.next())

    def test_all_four_distros_accepted(self):
        for d in ("ubuntu", "debian", "rocky", "almalinux"):
            self.assertTrue(at("iso", distro=d).can_next(), d)

    def test_blank_iso_path_is_missing(self):
        c = at("iso", iso_path="   ")
        self.assertEqual([i.key for i in c.issues()], ["gui.err.iso_required"])

    def test_changing_iso_path_clears_verified(self):
        c = at("iso")
        self.assertTrue(c.state.iso_verified)
        c.update(iso_path="/other.iso")
        self.assertFalse(c.state.iso_verified)
        self.assertFalse(c.can_next())

    def test_changing_distro_clears_verified(self):
        c = at("iso")
        c.update(distro="rocky")
        self.assertFalse(c.state.iso_verified)

    def test_same_value_keeps_verified(self):
        c = at("iso")
        c.update(iso_path="/tmp/x.iso", distro="ubuntu")
        self.assertTrue(c.state.iso_verified)

    def test_explicit_verified_with_new_path_is_honoured(self):
        c = at("iso")
        c.update(iso_path="/new.iso", iso_verified=True)
        self.assertTrue(c.state.iso_verified)

    def test_identity_valid(self):
        self.assertTrue(at("identity").can_next())

    def test_identity_bad_hostname(self):
        for bad in ("", "-x", "a b", "x" * 64, "bad_name"):
            c = at("identity", hostname=bad)
            self.assertIn("hostname", [i.field for i in c.issues()], bad)
            self.assertFalse(c.can_next(), bad)

    def test_identity_fqdn_ok(self):
        self.assertTrue(at("identity", hostname="web01.example.com").can_next())

    def test_identity_bad_username(self):
        for bad in ("", "Root", "root", "1abc", "a b"):
            c = at("identity", username=bad)
            self.assertIn("username", [i.field for i in c.issues()], bad)

    def test_identity_needs_key_or_hash(self):
        c = at("identity", ssh_keys=[])
        self.assertEqual([i.key for i in c.issues()], ["err.config.no_access"])
        c.update(password_hash=HASH)
        self.assertTrue(c.can_next())

    def test_identity_private_key_rejected(self):
        c = at("identity", ssh_keys=["-----BEGIN OPENSSH PRIVATE KEY-----"])
        issues = c.issues()
        self.assertEqual(issues[0].field, "ssh_keys")
        self.assertEqual(issues[0].key, "err.ssh.private_key")
        self.assertFalse(c.can_next())

    def test_identity_one_bad_key_blocks_even_with_good_one(self):
        c = at("identity", ssh_keys=[KEY, "ssh-ed25519 notbase64!!"])
        self.assertFalse(c.can_next())

    def test_identity_plaintext_password_rejected(self):
        c = at("identity", password_hash="hunter2")
        self.assertIn("password_hash", [i.field for i in c.issues()])

    def test_identity_static_network_valid(self):
        c = at("identity", network_mode="static", address="192.168.1.10/24", gateway="192.168.1.1",
               dns="1.1.1.1, 8.8.8.8")
        self.assertEqual(c.issues(), [])

    def test_identity_static_needs_address_and_gateway(self):
        c = at("identity", network_mode="static")
        self.assertEqual(c.issues()[0].key, "err.network.static_missing")

    def test_identity_static_gateway_outside(self):
        c = at("identity", network_mode="static", address="192.168.1.10/24", gateway="10.0.0.1")
        self.assertEqual(c.issues()[0].key, "err.network.gateway_outside")

    def test_identity_static_bad_address(self):
        c = at("identity", network_mode="static", address="192.168.1.10", gateway="192.168.1.1")
        self.assertEqual(c.issues()[0].key, "err.cidr.invalid")

    def test_identity_bad_dns_in_dhcp(self):
        c = at("identity", dns="not-an-ip")
        self.assertIn("dns", [i.field for i in c.issues()])
        c.update(dns="")
        self.assertTrue(c.can_next())

    def test_identity_bad_network_mode(self):
        c = at("identity", network_mode="wifi")
        self.assertEqual(c.issues()[0].key, "err.network.mode")

    def test_review_requires_previous_steps_still_valid(self):
        c = at("review")
        self.assertTrue(c.can_next())
        c.update(hostname="")
        self.assertFalse(c.can_next())
        c.update(hostname="ok", iso_path="/changed.iso")
        self.assertFalse(c.can_next())

    def test_review_fully_unattended_needs_ack(self):
        c = at("review", fully_unattended=True)
        self.assertEqual([i.key for i in c.issues()], ["gui.err.unattended_ack"])
        self.assertFalse(c.next())
        c.update(unattended_ack=True)
        self.assertTrue(c.next())

    def test_turning_unattended_off_clears_ack(self):
        c = at("review", fully_unattended=True, unattended_ack=True)
        c.update(fully_unattended=False)
        self.assertFalse(c.state.unattended_ack)
        c.update(fully_unattended=True)
        self.assertFalse(c.can_next())

    def test_usb_needs_device_and_exact_typed_id(self):
        c = at("usb", device="", device_confirm_text="")
        self.assertEqual(c.issues()[0].key, "gui.err.device_required")
        c.update(device="/dev/sdb")
        self.assertEqual(c.issues()[0].key, "gui.err.device_confirm")
        self.assertEqual(c.issues()[0].params, {"device": "/dev/sdb"})
        for wrong in ("", "sdb", "/dev/sdc", "/dev/SDB", "yes", "/dev/sdb1"):
            c.update(device_confirm_text=wrong)
            self.assertFalse(c.can_next(), wrong)
        c.update(device_confirm_text="  /dev/sdb \n")
        self.assertTrue(c.can_next())

    def test_changing_device_clears_typed_confirmation(self):
        c = at("usb")
        self.assertTrue(c.can_next())
        c.update(device="/dev/sdc")
        self.assertEqual(c.state.device_confirm_text, "")
        self.assertFalse(c.can_next())

    def test_confirmation_matches_helper(self):
        self.assertTrue(W.confirmation_matches("/dev/sdb", "/dev/sdb"))
        self.assertFalse(W.confirmation_matches("", ""))
        self.assertFalse(W.confirmation_matches(None, None))
        self.assertFalse(W.confirmation_matches("a", "A"))

    def test_write_step_gated_on_progress(self):
        c = at("write")
        self.assertFalse(c.can_next())
        self.assertEqual(c.issues()[0].key, "gui.err.write_pending")
        c.begin_write(3)
        self.assertFalse(c.can_next())
        c.write_step_done()
        c.write_step_done()
        self.assertFalse(c.can_next())
        c.write_step_done()
        self.assertTrue(c.can_next())
        self.assertTrue(c.next())
        self.assertEqual(c.step, "done")

    def test_write_failure_blocks_and_reports(self):
        c = at("write")
        c.begin_write(3)
        c.write_failed("disk vanished")
        self.assertFalse(c.can_next())
        issue = c.issues()[0]
        self.assertEqual((issue.key, issue.params), ("gui.err.write_failed", {"reason": "disk vanished"}))

    def test_cannot_begin_write_with_invalid_state(self):
        c = at("write")
        c.update(device_confirm_text="")
        with self.assertRaises(RuntimeError):
            c.begin_write(2)

    def test_cannot_begin_write_off_the_write_step(self):
        with self.assertRaises(RuntimeError):
            at("usb").begin_write(2)

    def test_done_is_last(self):
        c = at("done")
        self.assertFalse(c.can_next())
        self.assertFalse(c.next())
        self.assertEqual(c.step, "done")

    def test_next_returns_false_and_stays_when_gated(self):
        c = at("iso", iso_verified=False)
        self.assertFalse(c.next())
        self.assertEqual(c.step, "iso")

    def test_issue_message_localised(self):
        c = at("iso", iso_verified=False)
        issue = c.issues()[0]
        self.assertIn("verified", W.issue_message(issue, "en"))
        self.assertIn("verificado", W.issue_message(issue, "es"))


class NavigationTests(unittest.TestCase):
    def test_full_walk_through(self):
        c = ctl()
        seen = [c.step]
        c.update(**fields_for("usb"))
        while c.step != "write":
            self.assertTrue(c.next())
            seen.append(c.step)
        c.begin_write(1)
        c.write_step_done()
        self.assertTrue(c.next())
        seen.append(c.step)
        self.assertEqual(tuple(seen), STEPS)

    def test_back_from_first_step_is_noop(self):
        c = ctl()
        self.assertFalse(c.can_back())
        self.assertFalse(c.back())
        self.assertEqual(c.step, "welcome")

    def test_back_moves_one_step(self):
        c = at("identity")
        self.assertTrue(c.back())
        self.assertEqual(c.step, "iso")

    def test_back_keeps_entered_data(self):
        c = at("review")
        c.back()
        c.back()
        self.assertEqual(c.state.hostname, "srv1")
        self.assertTrue(c.next())

    def test_back_blocked_while_writing(self):
        c = at("write")
        c.begin_write(2)
        self.assertFalse(c.can_back())
        self.assertFalse(c.back())
        self.assertFalse(c.go_to("iso"))
        self.assertEqual(c.step, "write")

    def test_back_allowed_from_write_before_start_and_after_failure(self):
        c = at("write")
        self.assertTrue(c.can_back())
        c.begin_write(2)
        c.write_failed("x")
        self.assertTrue(c.can_back())

    def test_no_back_from_done(self):
        c = at("done")
        self.assertFalse(c.can_back())
        self.assertFalse(c.go_to("welcome"))

    def test_go_to_only_earlier_steps(self):
        c = at("review")
        self.assertTrue(c.go_to("iso"))
        self.assertEqual(c.step, "iso")
        self.assertFalse(c.go_to("usb"))      # forward jumps are not allowed
        self.assertFalse(c.go_to("iso"))      # same step
        self.assertFalse(c.go_to("nope"))

    def test_step_status(self):
        c = at("identity")
        self.assertEqual([c.step_status(s) for s in STEPS],
                         ["done", "done", "active", "todo", "todo", "todo", "todo"])

    def test_step_status_all_done_at_end(self):
        c = at("done")
        self.assertEqual(set(c.step_status(s) for s in STEPS), {"done"})

    def test_listeners_called_on_changes(self):
        c = ctl()
        calls = []
        c.subscribe(calls.append)
        c.update(distro="ubuntu")
        c.next()
        c.back()
        self.assertEqual(len(calls), 3)
        c.next()
        c.update(simulation=False)
        self.assertEqual(len(calls), 5)

    def test_failed_next_does_not_notify(self):
        c = at("iso", iso_verified=False)
        calls = []
        c.subscribe(calls.append)
        c.next()
        self.assertEqual(calls, [])


class ProgressTests(unittest.TestCase):
    def test_model(self):
        p = WriteProgress()
        self.assertEqual((p.status, p.fraction, p.percent), ("idle", 0.0, 0))
        p.start(4)
        self.assertTrue(p.running)
        p.step_started("partition")
        self.assertEqual(p.current, "partition")
        p.step_done()
        self.assertEqual((p.completed, p.fraction, p.percent), (1, 0.25, 25))
        p.step_done(); p.step_done(); p.step_done()
        self.assertTrue(p.succeeded)
        self.assertEqual(p.fraction, 1.0)
        self.assertEqual(p.current, "")

    def test_fail(self):
        p = WriteProgress()
        p.start(2)
        p.step_done()
        p.fail("boom")
        self.assertEqual((p.status, p.error), ("failed", "boom"))
        self.assertEqual(p.fraction, 0.5)
        with self.assertRaises(RuntimeError):
            p.step_done()

    def test_requires_running(self):
        p = WriteProgress()
        for call in (lambda: p.step_done(), lambda: p.step_started("x"), lambda: p.fail("x")):
            with self.assertRaises(RuntimeError):
                call()

    def test_start_needs_steps_and_resets(self):
        p = WriteProgress()
        with self.assertRaises(ValueError):
            p.start(0)
        p.start(2)
        p.fail("x")
        p.start(3)
        self.assertEqual((p.status, p.completed, p.error, p.total), ("running", 0, "", 3))

    def test_controller_progress_helpers_notify(self):
        c = at("write")
        calls = []
        c.subscribe(calls.append)
        c.begin_write(2)
        c.write_step_started("one")
        c.write_step_done()
        c.write_step_done()
        self.assertEqual(len(calls), 4)
        self.assertEqual(c.progress.percent, 100)

    def test_dataclass_fields_all_settable(self):
        c = ctl()
        for f in dataclasses.fields(WizardState):
            if f.name != "simulation":
                c.update(**{f.name: getattr(c.state, f.name)})


if __name__ == "__main__":
    unittest.main()
