"""Minimal command line: ``version`` and ``generate``."""
import argparse
import os
import sys

from . import __version__
from .answerfiles import DISTROS, InstallConfig, NetworkConfig, generate
from .i18n import LANGS, t
from .validate import ValidationError


def _build_parser():
    p = argparse.ArgumentParser(prog="server-boot-kit")
    p.add_argument("--lang", choices=LANGS, default="en", help="message language")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("version", help="print the version")
    g = sub.add_parser("generate", help="generate unattended-install answer files")
    g.add_argument("--distro", required=True, choices=DISTROS)
    g.add_argument("--hostname", required=True)
    g.add_argument("--username", required=True)
    g.add_argument("--ssh-key", action="append", default=[], help="SSH PUBLIC key (repeatable)")
    g.add_argument("--ssh-key-file", action="append", default=[], help="file with SSH PUBLIC keys, one per line")
    g.add_argument("--password-hash", help="crypt hash ($6$...), never a plaintext password")
    g.add_argument("--ssh-password-auth", action="store_true", help="allow SSH password login (off by default)")
    g.add_argument("--timezone", default="UTC")
    g.add_argument("--locale", default="en_US.UTF-8")
    g.add_argument("--keyboard", default="us")
    g.add_argument("--keyboard-variant", default="")
    g.add_argument("--address", help="static address in CIDR form; omit for DHCP")
    g.add_argument("--gateway")
    g.add_argument("--dns", help="comma separated DNS servers")
    g.add_argument("--interface", help="NIC name (default: any ethernet)")
    g.add_argument("--fully-unattended", action="store_true",
                   help="DANGER: erase a disk automatically WITHOUT asking")
    g.add_argument("--output-dir", help="write files here (default: print to stdout)")
    return p


def _read_keys(path):
    with open(path, encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]


def _cmd_generate(a):
    keys = list(a.ssh_key)
    for path in a.ssh_key_file:
        try:
            keys += _read_keys(path)
        except (OSError, UnicodeDecodeError) as exc:
            print(t("cli.generate.keyfile", a.lang, path=path, reason=exc.__class__.__name__),
                  file=sys.stderr)
            return 2
    net = NetworkConfig("static" if a.address else "dhcp", a.address, a.gateway, a.dns, a.interface)
    cfg = InstallConfig(
        a.hostname, a.username, keys, a.password_hash, a.timezone, a.locale,
        a.keyboard, a.keyboard_variant, net, a.ssh_password_auth, a.fully_unattended)
    files = generate(a.distro, cfg)
    if not files:
        print(t("cli.generate.no_files", a.lang))
        return 1
    if a.fully_unattended:
        print("WARNING: --fully-unattended erases a disk WITHOUT asking.", file=sys.stderr)
    if not a.output_dir:
        for name, text in sorted(files.items()):
            sys.stdout.write("### %s\n%s" % (name, text))
        return 0
    for name, text in sorted(files.items()):
        path = os.path.join(a.output_dir, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print(t("cli.generate.wrote", a.lang, path=path))
    return 0


def main(argv=None):
    parser = _build_parser()
    a = parser.parse_args(argv)
    if a.command == "version":
        print(t("cli.version", a.lang, version=__version__))
        return 0
    if a.command == "generate":
        try:
            return _cmd_generate(a)
        except ValidationError as exc:
            print("error: " + exc.message(a.lang), file=sys.stderr)
            return 2
    parser.print_help()
    return 1
