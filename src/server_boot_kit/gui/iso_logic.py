"""ISO page logic (step 2B-1b).  Pure Python, NO tkinter: testable headless.

A download or a local-file check runs ``work(progress, cancelled)`` on a worker thread; its events
travel through a ``queue.Queue`` that the page drains from the Tk thread (``IsoController.poll``).
The real work functions are injectable so tests use fakes (no network, no big files).
"""
import collections
import os
import queue
import re
import threading
import time

from .. import catalog, download, verify
from ..errors import OperationError, VerifyError
from ..validate import ValidationError

Request = collections.namedtuple("Request", "distro dest_dir fingerprint")
Snapshot = collections.namedtuple("Snapshot", "phase done total fraction speed eta")
CHECKED = (verify.CHECKSUM_VERIFIED, verify.SIGNATURE_VERIFIED)


class Cancelled(Exception):
    pass


class VerifyFailed(Exception):
    """The file exists but did not verify (``error`` is the VerifyError, or None for a bad signature)."""

    def __init__(self, path, error=None, state=""):
        Exception.__init__(self, path)
        self.path, self.error, self.state = path, error, state


# ---- formatting + speed/ETA --------------------------------------------------------

def format_size(n):
    n = float(n or 0)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return "%d B" % n if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1024.0


def format_speed(bps):
    return "-" if not bps else format_size(bps) + "/s"


def format_eta(seconds):
    if seconds is None or seconds < 0:
        return "--:--"
    s = int(seconds + 0.5)
    h, rest = divmod(s, 3600)
    return "%d:%02d:%02d" % (h, rest // 60, rest % 60) if h else "%02d:%02d" % (rest // 60, rest % 60)


class SpeedTracker(object):
    """Smoothed throughput and ETA from ``(done, total)`` samples; the clock is injectable."""

    def __init__(self, clock=time.monotonic, alpha=0.3, min_dt=0.25):
        self.clock, self.alpha, self.min_dt = clock, alpha, min_dt
        self.speed = 0.0
        self._t = self._d = None

    def update(self, phase, done, total):
        now = self.clock()
        if self._t is None or done < self._d:
            self._t, self._d = now, done
        elif now - self._t >= self.min_dt:
            inst = (done - self._d) / (now - self._t)
            self.speed = inst if not self.speed else self.alpha * inst + (1 - self.alpha) * self.speed
            self._t, self._d = now, done
        frac = min(1.0, done / float(total)) if total else 0.0
        eta = (total - done) / self.speed if total and self.speed > 0 else None
        return Snapshot(phase, done, total, frac, self.speed, eta)


# ---- background job -----------------------------------------------------------------

class BackgroundJob(object):
    """Runs ``work(progress, cancelled)`` in a daemon thread; events: progress/done/cancelled/error."""

    def __init__(self, work):
        self.work, self.events, self._stop = work, queue.Queue(), threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def cancel(self):
        self._stop.set()

    def _progress(self, phase, done, total):
        if self._stop.is_set():
            raise Cancelled()
        self.events.put(("progress", (phase, done, total)))

    def _run(self):
        try:
            self.events.put(("done", self.work(self._progress, self._stop.is_set)))
        except Cancelled:
            self.events.put(("cancelled", None))
        except BaseException as exc:      # reported to the UI, never lost with the thread
            self.events.put(("error", exc))

    def drain(self):
        out = []
        while True:
            try:
                out.append(self.events.get_nowait())
            except queue.Empty:
                return out


# ---- real work functions (replaced by fakes in tests) ---------------------------------

def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _verify(path, sha, sig, progress):
    size = os.path.getsize(path)
    try:
        res = verify.verify_file(path, sha, sig, progress=lambda d: progress("verify", d, size))
    except VerifyError as exc:
        raise VerifyFailed(path, exc, "failed")
    return path, res


def real_downloader(req, progress, cancelled):
    """Resolve the current ISO, download it (resumable) and verify it.  Returns ``(path, VerifyResult)``."""
    entry = catalog.get_entry(req.distro)
    if entry is None:
        raise ValidationError("err.distro.unknown", value=req.distro)
    progress("resolve", 0, None)
    text = download.fetch_text(catalog.checksum_url(entry))
    res = catalog.resolve(entry, text)
    os.makedirs(req.dest_dir, exist_ok=True)
    dest = os.path.join(req.dest_dir, res.name)
    sums, sig_path, sig = dest + ".checksums", None, None
    _write(sums, text)
    if req.fingerprint and entry.signature_name:
        sig_path = dest + ".checksums.sig"
        _write(sig_path, download.fetch_text(catalog.signature_url(entry)))
    if not os.path.exists(dest):
        download.download_file(res.url, dest, progress=lambda d, t: progress("download", d, t))
    if req.fingerprint:
        sig = verify.verify_signature(sums, req.fingerprint, sig_path)
    return _verify(dest, res.sha256, sig, progress)


def real_local_verifier(path, sha256, progress, cancelled):
    return _verify(path, sha256, None, progress)


def expected_sha256(text, filename):
    """A bare SHA-256, or a pasted checksum file listing ``filename``."""
    text = (text or "").strip()
    if not text:
        raise ValidationError("err.verify.no_expected")
    if len(text.split()) == 1:
        return verify.normalize_sha256(text)
    sums = verify.parse_checksums(text)
    if filename not in sums:
        raise ValidationError("err.verify.not_listed", name=filename)
    return sums[filename]


def shorten_hashes(text):
    """Abbreviate 64-hex digests in a message (``abcdef012345...89abcdef``) so it fits the page."""
    return re.sub(r"\b([0-9a-fA-F]{12})[0-9a-fA-F]{44}([0-9a-fA-F]{8})\b", "\\1...\\2", text)


def default_download_dir():
    home = os.path.expanduser("~")
    d = os.path.join(home, "Downloads")
    return d if os.path.isdir(d) else home


# ---- controller -----------------------------------------------------------------------

class IsoController(object):
    IDLE, RUNNING, DONE, FAILED, CANCELLED = "idle", "running", "done", "failed", "cancelled"

    def __init__(self, ctl, downloader=real_downloader, local_verifier=real_local_verifier,
                 download_dir=None, clock=time.monotonic):
        self.ctl, self.downloader, self.local_verifier = ctl, downloader, local_verifier
        self.download_dir = download_dir or default_download_dir()
        self.clock = clock
        self.mode = "download"
        self.status, self.snapshot, self.error, self.job, self.tracker = self.IDLE, None, None, None, None

    # -- starting / cancelling ---------------------------------------------------------
    @property
    def running(self):
        return self.status == self.RUNNING

    def _start(self, work):
        if self.running:
            return False
        self.status, self.error, self.snapshot = self.RUNNING, None, None
        self.tracker = SpeedTracker(self.clock)
        self.job = BackgroundJob(work)
        self.job.start()
        return True

    def start_download(self, fingerprint=""):
        distro = self.ctl.state.distro
        if self.running or not distro:
            return False
        try:
            fp = verify.normalize_fingerprint(fingerprint) if (fingerprint or "").strip() else ""
        except ValidationError as exc:
            self.status, self.error = self.FAILED, exc
            return False
        req = Request(distro, self.download_dir, fp)
        return self._start(lambda progress, cancelled: self.downloader(req, progress, cancelled))

    def start_local(self, path, hash_text=""):
        """Pick a local file.  With a SHA-256 / checksum text it is verified; without, it is unverified."""
        path = (path or "").strip()
        if self.running:
            return False
        if not path or not os.path.isfile(path):
            self.status, self.error = self.FAILED, ValidationError("err.verify.read", path=path)
            return False
        self.ctl.update(iso_path=path)
        if not (hash_text or "").strip():
            self.status, self.error = self.IDLE, None
            return True
        try:
            sha = expected_sha256(hash_text, os.path.basename(path))
        except ValidationError as exc:
            self.status, self.error = self.FAILED, exc
            return False
        return self._start(lambda progress, cancelled: self.local_verifier(path, sha, progress, cancelled))

    def cancel(self):
        if self.running:
            self.job.cancel()

    # -- Tk-thread side ----------------------------------------------------------------
    def poll(self):
        """Apply queued worker events; returns True if anything changed."""
        if not self.job:
            return False
        events = self.job.drain()
        for kind, payload in events:
            if kind == "progress":
                self.snapshot = self.tracker.update(*payload)
            elif kind == "done":
                self._finish_ok(*payload)
            elif kind == "cancelled":
                self.status = self.CANCELLED
            else:
                self._finish_error(payload)
            if kind != "progress":
                self.job = None
                break
        return bool(events)

    def _finish_ok(self, path, res):
        ok = res.state in CHECKED
        self.ctl.update(iso_path=path, iso_verified=ok, iso_check=res.state, iso_unverified_ok=False)
        self.status = self.DONE
        if not ok:
            self.error = ValidationError("gui.iso.err.sig_failed", detail=res.detail)

    def _finish_error(self, exc):
        self.status = self.FAILED
        if isinstance(exc, VerifyFailed):
            self.ctl.update(iso_path=exc.path, iso_verified=False, iso_check="failed", iso_unverified_ok=False)
            exc = exc.error or exc
        self.error = exc if isinstance(exc, ValidationError) else \
            ValidationError("gui.iso.err.unexpected", reason=exc.__class__.__name__)

    # -- derived UI state ----------------------------------------------------------------
    def chips(self):
        """``[(kind, i18n key)]`` for the verification chips of the chosen file."""
        st = self.ctl.state
        if not st.iso_path:
            return []
        if st.iso_check == "failed":
            return [("error", "gui.iso.chip.checksum_failed")]
        if st.iso_check == verify.SIGNATURE_VERIFIED:
            return [("ok", "gui.iso.chip.checksum_ok"), ("ok", "gui.iso.chip.signature_ok")]
        if st.iso_check == verify.CHECKSUM_VERIFIED:
            return [("ok", "gui.iso.chip.checksum_ok"), ("warn", "gui.iso.chip.signature_not_verified")]
        if st.iso_check == verify.SIGNATURE_NOT_VERIFIED:
            return [("ok", "gui.iso.chip.checksum_ok"), ("error", "gui.iso.chip.signature_failed")]
        return [("warn", "gui.iso.chip.unchecked")]

    def can_opt_unverified(self):
        st = self.ctl.state
        return bool(st.iso_path) and not st.iso_verified and not self.running

    def set_unverified_ok(self, value):
        """Only possible for a chosen, unverified file; returns the effective value."""
        value = bool(value) and self.can_opt_unverified()
        self.ctl.update(iso_unverified_ok=value)
        return value

    def banner_visible(self):
        st = self.ctl.state
        return bool(st.iso_unverified_ok and st.iso_path and not st.iso_verified)

    def set_mode(self, mode):
        if mode in ("download", "local") and not self.running:
            self.mode = mode
        return self.mode
