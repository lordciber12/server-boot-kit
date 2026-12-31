"""Typed confirmation: the user must type the exact device id.

There is no default answer, no ``yes`` and no way to confirm several devices
at once.  Case and spelling must match exactly (surrounding whitespace is ignored).
"""
from .i18n import t


def confirm_device(device, lang="en", input_fn=None, out=print):
    """True only if the typed text equals ``device.id``; EOF/empty/anything else is False."""
    input_fn = input_fn or input           # looked up at call time
    out(t("cli.confirm.warning", lang, device=device.description))
    try:
        typed = input_fn(t("cli.confirm.prompt", lang, device=device.id))
    except (EOFError, KeyboardInterrupt):
        return False
    return typed.strip() == device.id
