"""Write page logic (step 2B-2b).  Pure Python, NO tkinter: testable headless.

``WriteController`` builds the plan with ``plan.build_plan`` and runs it through ``runner.run_plan`` in a
worker thread.  SIMULATION is the default: ``run_plan(execute=False)`` only records the commands and
``subprocess`` is never touched.  A real write needs ALL of: simulation switch OFF, no
``SERVER_BOOT_KIT_SIMULATE=1`` lock, the typed device-id confirmation from the USB page still in the wizard
state, and root/Administrator rights (reported when missing, never obtained automatically).

The worker never touches the wizard state or any widget: it posts events on a queue and the UI thread
applies them with ``drain()`` (the page polls it), so the progress model is only changed from one thread.
"""
import collections
import os
import queue
import shlex
import shutil
import tempfile
import threading

from .. import bootpatch, devices as dev, iso9660, plan as planmod, runner
from ..errors import OperationError, SafetyError
from ..i18n import t
from ..validate import ValidationError
from . import review_logic
from .wizard import WriteProgress, confirmation_matches, validate_review, validate_usb

DEFAULT_LABEL = "SERVERBOOT"
BOOT_STEPS = 6                       # gui.write.boot.1 .. gui.write.boot.6
SIM_PACE = 0.25                      # seconds shown per simulated step (so the progress is visible)
_BOOT_CFG_NAMES = ("grub.cfg", "txt.cfg", "adtxt.cfg", "gtk.cfg", "adgtk.cfg", "isolinux.cfg", "syslinux.cfg")

IDLE, RUNNING, SUCCESS, FAILED, CANCELLED = "idle", "running", "success", "failed", "cancelled"

# kind: privileges | safety | step | invalid | operation | io | unexpected
ErrorInfo = collections.namedtuple("ErrorInfo", "kind key params")


class Cancelled(Exception):
    """Raised inside the worker (between two steps) when the user pressed Cancel."""


def map_error(exc):
    """Map any exception of the write path to an :class:`ErrorInfo` (i18n key + params, and a kind for the UI)."""
    if isinstance(exc, SafetyError):
        kind = "privileges" if exc.key in ("err.priv.root", "err.priv.admin") else "safety"
        return ErrorInfo(kind, exc.key, dict(exc.params))
    if isinstance(exc, OperationError):
        return ErrorInfo("step" if exc.key == "err.run.step_failed" else "operation", exc.key, dict(exc.params))
    if isinstance(exc, ValidationError):
        return ErrorInfo("invalid", exc.key, dict(exc.params))
    if isinstance(exc, OSError):
        return ErrorInfo("io", "gui.write.err.io", {"reason": exc.strerror or str(exc)})
    return ErrorInfo("unexpected", "gui.write.err.unexpected", {"reason": "%s: %s" % (type(exc).__name__, exc)})


def error_text(info, lang="en"):
    return t(info.key, lang, **info.params)


def command_text(argv):
    return " ".join(shlex.quote(a) for a in argv)


def inspect_iso(distro, iso_path, label):
    """``{path: patched bytes}`` for the boot configs of the ISO (also enforces the FAT32 4 GiB rule)."""
    with iso9660.Iso9660(iso_path) as img:
        entries = img.walk()
        iso9660.check_fat32(entries)
        out, matched = {}, 0
        for e in entries:
            if e.is_dir or e.path.rsplit("/", 1)[-1].lower() not in _BOOT_CFG_NAMES:
                continue
            res = bootpatch.patch_boot_config(distro, img.read(e.path).decode("utf-8", "replace"), label)
            matched += res.matched
            if res.changed:
                out[e.path] = res.text.encode("utf-8")
    if not matched:
        raise OperationError("err.write.no_bootcfg")
    return out


def stage_files(staging, iso_path, answers, patched):
    """REAL write only: extract the ISO and write answer files / patched configs under ``staging``."""
    iso9660.extract_iso(iso_path, os.path.join(staging, "iso"), fat32=True)
    for sub, files in (("answer", answers), ("patched", patched)):
        for rel, data in files.items():
            target = os.path.join(staging, sub, *rel.split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data if isinstance(data, bytes) else data.encode("utf-8"))


class WriteController(object):
    """``device_source()`` returns the offered ``devices.Device`` list (the page passes the USB controller's
    refreshed list).  ``run``, ``privileged``, ``inspector``, ``stager`` and ``staging_factory`` are injectable
    so tests never touch a real disk, ISO or subprocess."""

    def __init__(self, ctl, device_source, environ=None, run=None, privileged=None, inspector=None, stager=None,
                 staging_factory=None, pace=SIM_PACE, label=DEFAULT_LABEL):
        self.ctl, self.device_source = ctl, device_source
        self.environ = environ if environ is not None else getattr(ctl, "_environ", None)
        self.run, self.privileged = run, privileged
        self.inspector, self.stager = inspector or inspect_iso, stager or stage_files
        self.staging_factory = staging_factory or (lambda: tempfile.mkdtemp(prefix="server-boot-kit-"))
        self.pace, self.label = pace, label
        self.lang = ctl.state.lang
        self._q = queue.Queue()
        self._cancel = threading.Event()
        self._thread = None
        self._open_step = False
        self._reset()

    def _reset(self):
        self.log, self.items = [], []
        self.error, self.cancelled, self.simulated = None, False, None
        self.finished = False

    # -- queries -----------------------------------------------------------------------------
    @property
    def planned_simulation(self):
        """What a Start press would do right now (the env lock wins over the switch)."""
        return bool(self.ctl.state.simulation or self.ctl.simulation_locked)

    @property
    def active(self):
        """A worker is running, or its events are not applied yet."""
        return bool((self._thread is not None and self._thread.is_alive()) or not self._q.empty())

    @property
    def state(self):
        if self.cancelled:
            return CANCELLED
        if self.error is not None:
            return FAILED
        pr = self.ctl.progress
        if pr.status == WriteProgress.RUNNING:
            return RUNNING
        return SUCCESS if pr.succeeded else IDLE

    @property
    def cancelling(self):
        return self._cancel.is_set() and self.state == RUNNING

    @property
    def display_fraction(self):
        """Smooth model: finished steps count fully, the step in flight counts half (never reaches 1 until done)."""
        pr = self.ctl.progress
        if pr.succeeded:
            return 1.0
        if not pr.total:
            return 0.0
        inflight = 0.5 if (pr.running and pr.current) else 0.0
        return min(0.99, (pr.completed + inflight) / float(pr.total))

    def item_states(self):
        """One of done / active / failed / todo per checklist item."""
        pr, out = self.ctl.progress, []
        for i in range(len(self.items)):
            if i < pr.completed:
                out.append("done")
            elif i == pr.completed and pr.running:
                out.append("active")
            elif i == pr.completed and self.state == FAILED:
                out.append("failed")
            else:
                out.append("todo")
        return out

    def error_message(self, lang=None):
        return error_text(self.error, lang or self.lang) if self.error else ""

    # -- start / cancel ----------------------------------------------------------------------
    def start(self, threaded=True):
        """Validate, build the plan and start the worker.  Returns False (with ``self.error`` set) when refused."""
        if self.active or self.ctl.progress.running:
            return False
        self._reset()
        self._cancel.clear()
        self._open_step = False
        staging = None
        try:
            devices = list(self.device_source())             # re-listed: the stick may have been unplugged
            st = self.ctl.state
            for issue in validate_review(st) + validate_usb(st):
                raise ValidationError(issue.key, **issue.params)
            simulate = self.planned_simulation
            if not simulate and not confirmation_matches(st.device, st.device_confirm_text):
                raise SafetyError("err.confirm.declined")     # a real write needs the typed device id
            device = dev.find_device(devices, st.device)
            if device is None:
                raise ValidationError("err.device.not_found", value=st.device)
            answers = review_logic.answer_files(st)
            patched = self._inspect(st, simulate)
            staging = (os.path.join(tempfile.gettempdir(), "server-boot-kit-staging") if simulate
                       else self.staging_factory())
            p = planmod.build_plan(device, self.label, staging, sorted(answers), sorted(patched))
            self.items = [t("gui.write.step.prepare", self.lang)] + [s.description for s in p.steps]
            self.ctl.begin_write(len(self.items))
        except Exception as exc:
            if staging and not simulate:
                shutil.rmtree(staging, ignore_errors=True)
            self.error = map_error(exc)
            return False
        self.simulated = simulate
        job = (p, staging, answers, patched, simulate)
        if threaded:
            self._thread = threading.Thread(target=self._work, args=job, name="write-worker")
            self._thread.daemon = False                       # never abandon a running step at exit
            self._thread.start()
        else:
            self._work(*job)
            self.drain()
        return True

    def _inspect(self, st, simulate):
        if simulate and not os.path.isfile(st.iso_path):      # fake / missing ISO: only legitimate in simulation
            self._post("log", t("gui.write.log.iso_unread", self.lang))
            return {}
        return self.inspector(st.distro, st.iso_path, self.label)

    def discard(self):
        """Forget a finished / failed / cancelled result (the user went back).  A running write is untouched."""
        if self.active or self.ctl.progress.running:
            return False
        self.ctl.progress.reset()
        self._reset()
        return True

    def cancel(self):
        """Ask the worker to stop BEFORE the next step starts (a running command is never killed)."""
        if self.active:
            self._cancel.set()
            return True
        return False

    def wait(self, timeout=30):
        if self._thread is not None:
            self._thread.join(timeout)
        self.drain()

    # -- UI-thread side ------------------------------------------------------------------------
    def drain(self):
        """Apply the worker's queued events to the wizard progress model.  Returns True if anything changed."""
        changed = False
        while True:
            try:
                kind, *args = self._q.get_nowait()
            except queue.Empty:
                return changed
            changed = True
            pr = self.ctl.progress
            if kind == "log":
                self.log.append(args[0])
            elif kind == "start":
                if pr.running:
                    self.ctl.write_step_started(args[0])
            elif kind == "done":
                if pr.running:
                    self.ctl.write_step_done()
            elif kind == "fail":
                self.error = args[0]
                if pr.running:
                    self.ctl.write_failed(error_text(self.error, self.lang))
            elif kind == "cancel":
                self.cancelled = True
                if pr.running:
                    self.ctl.write_failed(t("gui.write.cancelled", self.lang))
            elif kind == "finished":
                self.finished = True

    # -- worker thread ---------------------------------------------------------------------------
    def _post(self, kind, *args):
        self._q.put((kind,) + args)

    def _check_cancel(self):
        if self._cancel.is_set():
            raise Cancelled()

    def _begin(self, description):
        self._post("start", description)
        self._open_step = True

    def _end(self):
        if self._open_step:
            self._post("done")
            self._open_step = False

    def _work(self, p, staging, answers, patched, simulate):
        lang, st = self.lang, self.ctl.state
        try:
            if simulate:
                self._post("log", t("gui.write.log.mode_sim", lang))
                self._simulate(p)
            else:
                self._post("log", t("gui.write.log.mode_real", lang, device=p.device.id))
                self._real(p, staging, answers, patched)
            self._post("log", t("gui.write.log.finished_sim" if simulate else "gui.write.log.finished_real", lang))
        except Cancelled:
            self._post("log", t("gui.write.cancelled", lang))
            self._post("cancel")
        except Exception as exc:                              # mapped, never raised into the UI thread
            self._post("fail", map_error(exc))
        finally:
            if not simulate and staging:
                shutil.rmtree(staging, ignore_errors=True)
            self._post("finished")

    def _pause(self):
        self._cancel.wait(self.pace)

    def _simulate(self, p):
        lang, st, total = self.lang, self.ctl.state, len(self.items)
        self._check_cancel()
        self._begin(self.items[0])
        self._post("log", t("gui.write.log.step", lang, n=1, total=total, step=self.items[0]))
        self._post("log", t("gui.write.log.prepare_sim", lang, iso=os.path.basename(st.iso_path) or "ISO"))
        self._pause()
        self._end()
        res = runner.run_plan(p, execute=False, environ=self.environ)    # records only; subprocess is not touched
        for n, (step, _code) in enumerate(res.records, 2):
            self._check_cancel()
            self._begin(step.description)
            self._post("log", t("gui.write.log.step", lang, n=n, total=total, step=step.description))
            self._post("log", t("gui.write.log.cmd_sim", lang, cmd=command_text(step.argv)))
            self._pause()
            self._end()

    def _real(self, p, staging, answers, patched):
        lang, st, total = self.lang, self.ctl.state, len(self.items)
        runner.require_privileges(p.platform, self.privileged)         # reported, never worked around
        self._check_cancel()
        self._begin(self.items[0])
        self._post("log", t("gui.write.log.step", lang, n=1, total=total, step=self.items[0]))
        self._post("log", t("gui.write.log.prepare_real", lang, iso=os.path.basename(st.iso_path)))
        self.stager(staging, st.iso_path, answers, patched)
        self._end()
        count = [1]

        def on_step(step):                                    # called by the runner right before each step
            self._end()
            self._check_cancel()
            count[0] += 1
            self._begin(step.description)
            self._post("log", t("gui.write.log.step", lang, n=count[0], total=total, step=step.description))
            self._post("log", t("gui.write.log.cmd", lang, cmd=command_text(step.argv)))
        runner.run_plan(p, execute=True, environ=self.environ, run=self.run, privileged=self.privileged,
                        on_step=on_step)
        self._end()
