"""Command line: ``version``, ``generate``, ``catalog``, ``download``, ``verify``,
``list-devices`` and ``write``.

Exit codes: 0 ok, 1 no command/nothing to do, 2 invalid input, 3 network/file/ISO
failure, 4 verification failed, 5 refused for safety (bad device, no typed
confirmation, missing privileges).
"""
import argparse
import os
import shutil
import sys
import tempfile

from . import (__version__, bootpatch, catalog, confirm, devices, download, iso9660, plan,
               runner, verify)
from .answerfiles import DISTROS, InstallConfig, NetworkConfig, generate
from .errors import EXIT_FAIL, EXIT_OK, EXIT_SAFETY, EXIT_USAGE, EXIT_VERIFY, OperationError, SafetyError
from .i18n import LANGS, t
from .validate import ValidationError


def _build_parser():
    p = argparse.ArgumentParser(prog="server-boot-kit")
    p.add_argument("--lang", choices=LANGS, default="en", help="message language")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("version", help="print the version")
    sub.add_parser("gui", help="open the graphical wizard (needs tkinter and a display; exit 2 otherwise)")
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

    c = sub.add_parser("catalog", help="list the official ISOs this tool knows")
    c.add_argument("--resolve", action="store_true", help="fetch the checksum files and show the current ISO names")

    d = sub.add_parser("download", help="download an official ISO (HTTPS, allow-listed hosts only) and verify it")
    d.add_argument("--distro", required=True, choices=DISTROS)
    d.add_argument("--output-dir", default=".")
    d.add_argument("--use-fallback", action="store_true", help="accept the pinned (possibly stale) ISO name")
    d.add_argument("--fingerprint", help="GPG fingerprint YOU trust, to also verify the checksum file signature")
    d.add_argument("--keyfile", help="file with the public key for --fingerprint")

    v = sub.add_parser("verify", help="verify an ISO against a SHA-256 value or checksum file")
    v.add_argument("iso")
    v.add_argument("--sha256")
    v.add_argument("--checksum-file")
    v.add_argument("--name", help="file name to look up in the checksum file (default: the ISO's name)")
    v.add_argument("--signature", help="detached signature of the checksum file (omit for clearsigned files)")
    v.add_argument("--fingerprint", help="GPG fingerprint YOU trust (never guessed)")
    v.add_argument("--keyfile", help="file with the public key for --fingerprint")

    ld = sub.add_parser("list-devices", help="list disks the tool would offer (read-only)")
    ld.add_argument("--allow-fixed-disk", action="store_true")
    ld.add_argument("--all", action="store_true", help="also show refused disks and why")
    ld.add_argument("--devices-json", help="read a saved lsblk/PowerShell JSON file instead of running the command")
    ld.add_argument("--platform", choices=("linux", "windows"), help="platform of --devices-json (default: this OS)")

    w = sub.add_parser("write", help="build USB: prints the plan; executes only with --write + typed confirmation")
    w.add_argument("--iso", required=True)
    w.add_argument("--device", required=True, help="/dev/sdX or PhysicalDriveN")
    w.add_argument("--distro", required=True, choices=DISTROS)
    w.add_argument("--label", default="SERVERBOOT", help="FAT32 label (1-11 of A-Z 0-9 _ -)")
    w.add_argument("--answer-dir", help="directory made by 'generate --output-dir'")
    w.add_argument("--sha256")
    w.add_argument("--checksum-file")
    w.add_argument("--i-know-unverified", action="store_true", help="the ONLY way to skip checksum verification")
    w.add_argument("--allow-fixed-disk", action="store_true")
    w.add_argument("--partition-tool", choices=("sgdisk", "parted"), default="sgdisk")
    w.add_argument("--write", action="store_true", help="really write (needs root/admin and typed confirmation)")
    w.add_argument("--devices-json", help="dry-run only: saved lsblk/PowerShell JSON")
    w.add_argument("--platform", choices=("linux", "windows"))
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


def _platform(a):
    if getattr(a, "platform", None):
        return a.platform
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    raise ValidationError("err.os.unsupported")


def _read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        raise ValidationError("err.verify.read", path=path)


def _percent_printer():
    last = [-1]

    def cb(done, total):
        if total:
            pct = done * 100 // total
            if pct != last[0] and pct % 5 == 0:
                last[0] = pct
                print(t("cli.download.progress", _LANG[0], percent=pct), file=sys.stderr)
    return cb


_LANG = ["en"]


def _fetch(url):
    return download.fetch_text(url)


def _cmd_catalog(a):
    for e in catalog.ENTRIES:
        print(t("cli.catalog.line", a.lang, distro=e.key, name=e.name, url=catalog.checksum_url(e),
                fallback=e.fallback_iso))
        if a.resolve:
            r = catalog.resolve(e, _fetch(catalog.checksum_url(e)), allow_fallback=True)
            print(t("cli.catalog.current", a.lang, name=r.name))
    return EXIT_OK


def _signature_check(a, checksum_path, sig_path):
    if not a.fingerprint:
        return None
    return verify.verify_signature(checksum_path, a.fingerprint, sig_path, a.keyfile)


def _report(a, res):
    key = {verify.CHECKSUM_VERIFIED: "cli.verify.checksum_ok",
           verify.SIGNATURE_VERIFIED: "cli.verify.signature_ok",
           verify.SIGNATURE_NOT_VERIFIED: "cli.verify.signature_bad"}[res.state]
    print(t(key, a.lang, sha=res.sha256, detail=res.detail))
    return EXIT_VERIFY if res.state == verify.SIGNATURE_NOT_VERIFIED else EXIT_OK


def _cmd_download(a):
    e = catalog.get_entry(a.distro)
    text = _fetch(catalog.checksum_url(e))
    r = catalog.resolve(e, text, allow_fallback=a.use_fallback)
    print(t("cli.download.resolved", a.lang, distro=e.key, name=r.name, url=r.url))
    if r.from_fallback:
        print(t("cli.download.stale", a.lang, name=r.name), file=sys.stderr)
    os.makedirs(a.output_dir, exist_ok=True)
    dest = os.path.join(a.output_dir, r.name)
    sums = dest + ".checksums"
    with open(sums, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    sig_path = None
    if a.fingerprint and e.signature_name:
        sig_path = dest + ".checksums.sig"
        with open(sig_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(_fetch(catalog.signature_url(e)))
    download.download_file(r.url, dest, progress=_percent_printer())
    print(t("cli.download.done", a.lang, path=dest))
    res = verify.verify_file(dest, r.sha256, _signature_check(a, sums, sig_path))
    return _report(a, res)


def _expected_sha(a, name):
    if a.sha256:
        return verify.normalize_sha256(a.sha256)
    if a.checksum_file:
        sums = verify.parse_checksums(_read_text(a.checksum_file))
        if name not in sums:
            raise ValidationError("err.verify.not_listed", name=name)
        return sums[name]
    return None


def _cmd_verify(a):
    expected = _expected_sha(a, a.name or os.path.basename(a.iso))
    if not expected:
        raise ValidationError("err.verify.no_expected")
    if a.signature and not a.fingerprint:
        raise ValidationError("err.verify.sig_needs_fp")
    if a.fingerprint and not a.checksum_file:
        raise ValidationError("err.verify.no_expected")
    sig = _signature_check(a, a.checksum_file, a.signature)
    try:
        res = verify.verify_file(a.iso, expected, sig)
    except OSError:
        raise ValidationError("err.verify.read", path=a.iso)
    return _report(a, res)


def _load_devices(a):
    plat = _platform(a)
    if a.devices_json:
        parse = devices.parse_lsblk if plat == "linux" else devices.parse_windows
        return parse(_read_text(a.devices_json))
    return devices.list_devices(plat)


def _cmd_list_devices(a):
    devs = _load_devices(a)
    shown = 0
    for d in devs:
        ok, reason = d.eligibility(a.allow_fixed_disk)
        if ok:
            print(t("cli.devices.ok", a.lang, description=d.description))
        elif a.all:
            print(t("cli.devices.refused", a.lang, description=d.description,
                    reason=t(reason, a.lang, device=d.id)))
        else:
            continue
        shown += 1
    if not shown:
        print(t("cli.devices.none", a.lang))
    return EXIT_OK


_BOOT_CFG_NAMES = ("grub.cfg", "txt.cfg", "adtxt.cfg", "gtk.cfg", "adgtk.cfg", "isolinux.cfg", "syslinux.cfg")


def _read_answer_dir(path):
    out = {}
    try:
        for root, _, names in os.walk(path):
            for n in names:
                full = os.path.join(root, n)
                with open(full, "rb") as fh:
                    out[os.path.relpath(full, path).replace(os.sep, "/")] = fh.read()
    except OSError:
        raise ValidationError("err.answer.dir", path=path)
    if not out:
        raise ValidationError("err.answer.dir", path=path)
    return out


def _patched_configs(a, img, entries):
    """{path: patched bytes} for boot configs in the ISO whose kernel lines changed."""
    out, matched = {}, 0
    for e in entries:
        if e.is_dir or e.path.rsplit("/", 1)[-1].lower() not in _BOOT_CFG_NAMES:
            continue
        res = bootpatch.patch_boot_config(a.distro, img.read(e.path).decode("utf-8", "replace"), a.label)
        matched += res.matched
        if res.changed:
            out[e.path] = res.text.encode("utf-8")
    if not matched:
        raise OperationError("err.write.no_bootcfg")
    return out


def _stage(staging, iso_path, answers, patched):
    iso9660.extract_iso(iso_path, os.path.join(staging, "iso"), fat32=True)
    for sub, files in (("answer", answers), ("patched", patched)):
        for rel, data in files.items():
            target = os.path.join(staging, sub, *rel.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data)


def _cmd_write(a):
    if a.write and a.devices_json:
        raise ValidationError("err.write.json_with_write")
    answers = _read_answer_dir(a.answer_dir) if a.answer_dir else {}
    expected = _expected_sha(a, os.path.basename(a.iso))
    if expected is None and not a.i_know_unverified:
        raise ValidationError("err.write.need_checksum")
    if expected is not None:
        res = verify.verify_file(a.iso, expected)
        print(t("cli.verify.checksum_ok", a.lang, sha=res.sha256))
    else:
        print(t("cli.write.unverified", a.lang), file=sys.stderr)

    dev = devices.find_device(_load_devices(a), a.device)
    if dev is None:
        raise ValidationError("err.device.not_found", value=a.device)
    ok, reason = dev.eligibility(a.allow_fixed_disk)
    if not ok:
        raise SafetyError(reason, device=dev.id)

    try:
        with iso9660.Iso9660(a.iso) as img:
            entries = img.walk()
            iso9660.check_fat32(entries)
            patched = _patched_configs(a, img, entries) if answers else {}
    except OSError:
        raise ValidationError("err.verify.read", path=a.iso)

    simulate = (not a.write) or runner.simulation_forced()
    staging = os.path.join(tempfile.gettempdir(), "server-boot-kit-staging") if simulate \
        else tempfile.mkdtemp(prefix="server-boot-kit-")
    try:
        p = plan.build_plan(dev, a.label, staging, sorted(answers), sorted(patched),
                            a.allow_fixed_disk, a.partition_tool)
        sys.stdout.write(p.render())
        if not a.write:
            print(t("cli.write.plan_only", a.lang))
            return EXIT_OK
        if not simulate:
            runner.require_privileges(p.platform)
        if not confirm.confirm_device(dev, a.lang):
            raise SafetyError("err.confirm.declined")
        if simulate:
            runner.run_plan(p)
            print(t("cli.write.simulated", a.lang))
            return EXIT_OK
        _stage(staging, a.iso, answers, patched)
        total = len(p.steps)
        count = [0]

        def on_step(step):
            count[0] += 1
            print(t("cli.write.step", a.lang, n=count[0], total=total, description=step.description))
        runner.run_plan(p, execute=True, on_step=on_step)
        print(t("cli.write.done", a.lang))
        return EXIT_OK
    finally:
        if not simulate:
            shutil.rmtree(staging, ignore_errors=True)


_COMMANDS = {"generate": _cmd_generate, "catalog": _cmd_catalog, "download": _cmd_download,
             "verify": _cmd_verify, "list-devices": _cmd_list_devices, "write": _cmd_write}


def _cmd_gui(a):
    from .gui import app          # lazy: the CLI must work without tkinter
    return app.launch(a.lang)


def main(argv=None):
    parser = _build_parser()
    a = parser.parse_args(argv)
    _LANG[0] = a.lang
    if a.command == "gui":
        return _cmd_gui(a)
    if a.command == "version":
        print(t("cli.version", a.lang, version=__version__))
        return 0
    handler = _COMMANDS.get(a.command)
    if handler is None:
        parser.print_help()
        return EXIT_FAIL
    try:
        return handler(a)
    except ValidationError as exc:
        print("error: " + exc.message(a.lang), file=sys.stderr)
        return getattr(exc, "exit_code", EXIT_USAGE)
