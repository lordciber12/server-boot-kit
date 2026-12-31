"""Runtime error types and CLI exit codes (step 1B).

Input problems stay :class:`~server_boot_kit.validate.ValidationError` (exit 2).
Everything below carries an i18n key too, so the CLI can print it in the
chosen language, and an ``exit_code`` the CLI returns.
"""
from .validate import ValidationError

EXIT_OK = 0
EXIT_FAIL = 1       # no command / nothing to do
EXIT_USAGE = 2      # invalid input
EXIT_IO = 3         # network, file or ISO-format failure
EXIT_VERIFY = 4     # checksum/signature check failed
EXIT_SAFETY = 5     # refused for safety: bad device, no confirmation, no privileges


class OperationError(ValidationError):
    exit_code = EXIT_IO


class NetworkError(OperationError):
    exit_code = EXIT_IO


class IsoError(OperationError):
    exit_code = EXIT_IO


class VerifyError(OperationError):
    exit_code = EXIT_VERIFY


class SafetyError(OperationError):
    exit_code = EXIT_SAFETY
