import os
import unittest

from . import helpers
from server_boot_kit.answerfiles import (InstallConfig, NetworkConfig, debian_preseed, generate,
                                         kickstart, ubuntu_autoinstall)
from server_boot_kit.passwd import sha512_crypt
from server_boot_kit.validate import ValidationError

try:
    import yaml
except ImportError:  # PyYAML is optional, tests only
    yaml = None

KEY = helpers.make_key("ssh-ed25519", "tony@laptop")
KEY2 = helpers.make_key("ssh-rsa", "ops@work", seed=7)
HASH = sha512_crypt("not-a-real-password", "goldensalt", 5000)
STATIC = dict(address="192.168.1.10/24", gateway="192.168.1.1", dns="1.1.1.1,9.9.9.9")


def cfg(**kw):
    base = dict(hostname="srv1.example.org", username="admin", ssh_keys=[KEY],
                timezone="Europe/Madrid", locale="es_ES.UTF-8", keyboard_layout="es")
    net = kw.pop("net", None)
    base.update(kw)
    if net:
        base["network"] = NetworkConfig("static", **net)
    return InstallConfig(**base)


def check_golden(tc, name, text):
    path = os.path.join(helpers.GOLDEN_DIR, name)
    if os.environ.get("SBK_UPDATE_GOLDEN") == "1":
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    tc.assertEqual(helpers.read_golden(name), text, "golden mismatch: " + name)


class GoldenTests(unittest.TestCase):
    def test_ubuntu_default(self):
        f = ubuntu_autoinstall(cfg())
        check_golden(self, "ubuntu_default.user-data", f["user-data"])
        check_golden(self, "ubuntu_default.meta-data", f["meta-data"])

    def test_ubuntu_static_hash_unattended(self):
        f = ubuntu_autoinstall(cfg(net=STATIC, password_hash=HASH, ssh_keys=[KEY, KEY2],
                                   fully_unattended=True))
        check_golden(self, "ubuntu_static_unattended.user-data", f["user-data"])

    def test_debian_default(self):
        check_golden(self, "debian_default.preseed.cfg", debian_preseed(cfg()))

    def test_debian_static_unattended(self):
        check_golden(self, "debian_static_unattended.preseed.cfg",
                     debian_preseed(cfg(net=STATIC, password_hash=HASH, fully_unattended=True)))

    def test_rocky_default(self):
        check_golden(self, "rocky_default.ks.cfg", kickstart(cfg()))

    def test_rocky_static_unattended(self):
        check_golden(self, "rocky_static_unattended.ks.cfg",
                     kickstart(cfg(net=STATIC, password_hash=HASH, fully_unattended=True)))


class ConfigTests(unittest.TestCase):
    def test_requires_some_access(self):
        with self.assertRaises(ValidationError) as cm:
            cfg(ssh_keys=[])
        self.assertEqual(cm.exception.key, "err.config.no_access")

    def test_password_hash_only_is_ok(self):
        self.assertTrue(cfg(ssh_keys=[], password_hash=HASH).password_hash)

    def test_plaintext_password_rejected(self):
        with self.assertRaises(ValidationError):
            cfg(password_hash="hunter2")

    def test_private_key_rejected_in_config(self):
        with self.assertRaises(ValidationError):
            cfg(ssh_keys=["-----BEGIN OPENSSH PRIVATE KEY-----"])

    def test_duplicate_keys_collapsed(self):
        self.assertEqual(len(cfg(ssh_keys=[KEY, KEY]).ssh_keys), 1)

    def test_static_validation(self):
        with self.assertRaises(ValidationError):
            NetworkConfig("static", address="10.0.0.5/24")
        with self.assertRaises(ValidationError):
            NetworkConfig("static", address="10.0.0.5/24", gateway="10.0.1.1")
        with self.assertRaises(ValidationError):
            NetworkConfig("static", address="10.0.0.5/24", gateway="2001:db8::1")
        with self.assertRaises(ValidationError):
            NetworkConfig("bogus")

    def test_hostname_split(self):
        c = cfg()
        self.assertEqual((c.short_hostname, c.domain), ("srv1", "example.org"))

    def test_no_plaintext_in_outputs(self):
        for text in list(ubuntu_autoinstall(cfg(password_hash=HASH)).values()) + \
                [debian_preseed(cfg(password_hash=HASH)), kickstart(cfg(password_hash=HASH))]:
            self.assertNotIn("not-a-real-password", text)
        self.assertIn(HASH, ubuntu_autoinstall(cfg(password_hash=HASH))["user-data"])
        self.assertIn(HASH, debian_preseed(cfg(password_hash=HASH)))
        self.assertIn(HASH, kickstart(cfg(password_hash=HASH)))


class SafetyTests(unittest.TestCase):
    def test_default_is_interactive_for_disks(self):
        u = ubuntu_autoinstall(cfg())["user-data"]
        self.assertIn("interactive-sections:\n    - storage", u)
        self.assertNotIn("layout:\n      name:", u)
        d = debian_preseed(cfg())
        for needle in ("partman", "confirm"):
            self.assertNotIn("d-i " + needle, d)
        k = kickstart(cfg())
        for needle in ("autopart", "clearpart", "zerombr", "ignoredisk", "%pre"):
            self.assertNotIn(needle, k)

    def test_unattended_partitions_and_warns(self):
        u = ubuntu_autoinstall(cfg(fully_unattended=True))["user-data"]
        self.assertNotIn("interactive-sections", u)
        self.assertIn("storage:", u)
        self.assertIn("RED WARNING", u)
        d = debian_preseed(cfg(fully_unattended=True))
        self.assertIn("d-i partman/confirm boolean true", d)
        self.assertIn("RED WARNING", d)
        k = kickstart(cfg(fully_unattended=True))
        self.assertIn("autopart", k)
        self.assertIn("RED WARNING", k)

    def test_password_ssh_disabled_by_default_everywhere(self):
        self.assertIn("allow-pw: false", ubuntu_autoinstall(cfg())["user-data"])
        self.assertIn("PasswordAuthentication no", debian_preseed(cfg()))
        self.assertIn("PasswordAuthentication no", kickstart(cfg()))

    def test_password_ssh_opt_in(self):
        c = cfg(password_hash=HASH, ssh_password_auth=True)
        self.assertIn("allow-pw: true", ubuntu_autoinstall(c)["user-data"])
        self.assertIn("PasswordAuthentication yes", debian_preseed(c))
        self.assertIn("PasswordAuthentication yes", kickstart(c))

    def test_key_only_locks_password_and_passwordless_sudo(self):
        self.assertIn("lock_passwd: true", ubuntu_autoinstall(cfg())["user-data"])
        self.assertIn("NOPASSWD", debian_preseed(cfg()))
        self.assertIn("--lock", kickstart(cfg()))
        h = cfg(password_hash=HASH)
        self.assertNotIn("NOPASSWD", ubuntu_autoinstall(h)["user-data"])
        self.assertNotIn("NOPASSWD", kickstart(h))

    def test_root_login_disabled(self):
        self.assertIn("passwd/root-login boolean false", debian_preseed(cfg()))
        self.assertIn("rootpw --lock", kickstart(cfg()))


class NetworkOutputTests(unittest.TestCase):
    def test_dhcp(self):
        self.assertIn("dhcp4: true", ubuntu_autoinstall(cfg())["user-data"])
        self.assertNotIn("netcfg/disable_autoconfig", debian_preseed(cfg()))
        self.assertIn("--bootproto=dhcp", kickstart(cfg()))

    def test_static_v4(self):
        c = cfg(net=STATIC)
        u = ubuntu_autoinstall(c)["user-data"]
        self.assertIn('addresses: ["192.168.1.10/24"]', u)
        self.assertIn('via: "192.168.1.1"', u)
        d = debian_preseed(c)
        self.assertIn("netcfg/get_netmask string 255.255.255.0", d)
        self.assertIn("netcfg/get_nameservers string 1.1.1.1 9.9.9.9", d)
        k = kickstart(c)
        self.assertIn("--ip=192.168.1.10 --netmask=255.255.255.0 --gateway=192.168.1.1", k)

    def test_static_v6(self):
        c = cfg(net=dict(address="2001:db8::10/64", gateway="2001:db8::1", dns="2001:4860:4860::8888"))
        self.assertIn('"::/0"', ubuntu_autoinstall(c)["user-data"])
        self.assertIn("--ipv6=2001:db8::10/64 --ipv6gateway=2001:db8::1", kickstart(c))
        with self.assertRaises(ValidationError) as cm:
            debian_preseed(c)
        self.assertEqual(cm.exception.key, "err.network.ipv6_unsupported")

    def test_named_interface(self):
        c = InstallConfig("h", "admin", [KEY], network=NetworkConfig(interface="ens3"))
        self.assertIn('name: "ens3"', ubuntu_autoinstall(c)["user-data"])
        self.assertIn("--device=ens3", kickstart(c))


class StructureTests(unittest.TestCase):
    def test_generate_paths(self):
        c = cfg()
        self.assertEqual(sorted(generate("ubuntu", c)), ["nocloud/meta-data", "nocloud/user-data"])
        self.assertEqual(list(generate("debian", c)), ["preseed.cfg"])
        self.assertEqual(list(generate("Rocky", c)), ["ks.cfg"])
        self.assertIn("AlmaLinux", generate("almalinux", c)["ks.cfg"])
        with self.assertRaises(ValidationError):
            generate("windows", c)

    def test_ubuntu_header_and_meta(self):
        f = ubuntu_autoinstall(cfg())
        self.assertTrue(f["user-data"].startswith("#cloud-config\n"))
        self.assertIn("instance-id:", f["meta-data"])

    def test_no_crlf_and_trailing_newline(self):
        for text in [debian_preseed(cfg()), kickstart(cfg())] + list(ubuntu_autoinstall(cfg()).values()):
            self.assertNotIn("\r", text)
            self.assertTrue(text.endswith("\n"))

    def test_kickstart_sections_balanced(self):
        k = kickstart(cfg(fully_unattended=True))
        opens = sum(1 for l in k.splitlines() if l.split(" ")[0] in ("%pre", "%post", "%packages"))
        self.assertEqual(opens, k.splitlines().count("%end"))

    def test_preseed_lines_are_wellformed(self):
        text = debian_preseed(cfg(net=STATIC, fully_unattended=True))
        joined = text.replace("\\\n", " ")
        for line in joined.splitlines():
            if line and not line.startswith("#"):
                self.assertRegex(line, r"^(d-i|tasksel) \S+ (string|boolean|select|multiselect|password|note)\b")

    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_ubuntu_yaml_parses(self):
        for c in (cfg(), cfg(net=STATIC, password_hash=HASH, ssh_keys=[KEY, KEY2], fully_unattended=True)):
            data = yaml.safe_load(ubuntu_autoinstall(c)["user-data"])
            ai = data["autoinstall"]
            self.assertEqual(ai["version"], 1)
            user = ai["user-data"]["users"][0]
            self.assertEqual(user["name"], "admin")
            self.assertEqual(user["ssh_authorized_keys"], c.ssh_keys)
            self.assertEqual("storage" in ai.get("interactive-sections", []), not c.fully_unattended)
        meta = yaml.safe_load(ubuntu_autoinstall(cfg())["meta-data"])
        self.assertEqual(meta["local-hostname"], "srv1")


if __name__ == "__main__":
    unittest.main()
