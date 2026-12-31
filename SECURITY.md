# Security policy

## Reporting a vulnerability

Please **do not** open a public issue for a security problem. Use GitHub's private vulnerability reporting
("Security" tab -> "Report a vulnerability") on the repository, if it is enabled, or contact the maintainer
(Anthony Atencio / ElementX Corporation) through the contact details on their GitHub profile. Include the version,
the steps to reproduce and the impact. This is a volunteer project: there is no guaranteed response time.

## Supported versions

Only the latest release (currently 0.1.0).

## What matters most here

- **Wrong disk.** Anything that could make the tool erase a disk other than the one the user typed, or a system
  disk, is a security bug.
- **Checksum / signature bypass**, or fetching from a host outside the allow-list.
- **Secrets on the stick.** The USB stick holds SSH *public* keys and a password *hash* (never a password or a
  private key). Anyone holding the stick can attempt to crack the hash; keep it safe and prefer key-only login.
- **Fully unattended mode erases the server's disk without asking.** That is documented behaviour, off by default,
  not a vulnerability.

## Known limits

Not verified on real hardware, Windows, real ISOs or the live network (see the README). The program never elevates
its own privileges and has no telemetry.
