"""Execute a plan -- or, by default, only SIMULATE it.

Real execution needs ``execute=True`` AND the environment variable
``SERVER_BOOT_KIT_SIMULATE`` not set to ``1`` (that value forces simulation,
whatever the caller asked).  Simulation records the commands and runs nothing:
``subprocess`` is never touched.  Missing privileges are reported, never
worked around: this program does not elevate itself.
"""
import collections
import os
import subprocess

from .errors import OperationError, SafetyError

SIMULATE_ENV = "SERVER_BOOT_KIT_SIMULATE"

RunResult = collections.namedtuple("RunResult", "simulated records")   # records: [(Step, returncode|None)]


def simulation_forced(environ=None):
    return (os.environ if environ is None else environ).get(SIMULATE_ENV) == "1"


def is_privileged(platform):
    """True when running as root (Linux) or elevated administrator (Windows)."""
    if platform == "windows":
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
    geteuid = getattr(os, "geteuid", None)
    return geteuid is not None and geteuid() == 0


def require_privileges(platform, privileged=None):
    ok = is_privileged(platform) if privileged is None else privileged
    if not ok:
        raise SafetyError("err.priv.admin" if platform == "windows" else "err.priv.root")


def run_plan(plan, execute=False, environ=None, run=None, privileged=None, on_step=None):
    """Simulate (default) or execute ``plan``.  Real execution stops at the first
    failing step and raises :class:`OperationError`."""
    if not execute or simulation_forced(environ):
        return RunResult(True, [(s, None) for s in plan.steps])
    require_privileges(plan.platform, privileged)
    run = run or subprocess.run          # looked up at call time
    records = []
    for step in plan.steps:
        if on_step:
            on_step(step)
        p = run(step.argv, shell=False)
        records.append((step, p.returncode))
        if p.returncode != 0:
            raise OperationError("err.run.step_failed", step=step.description, code=p.returncode)
    return RunResult(False, records)
