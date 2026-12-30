"""HTTPS-only, allow-listed, resumable downloads (standard library only).

Every URL, including each redirect target, must be ``https`` on an allow-listed
host (:data:`server_boot_kit.catalog.ALLOWED_HOSTS`).  Tests use the explicit,
test-only ``allowed_hosts`` / ``test_only_allow_http`` parameters to talk to a
local server; the CLI never sets them.
"""
import http.client
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import __version__
from .catalog import ALLOWED_HOSTS
from .errors import NetworkError

CHUNK = 1 << 16
_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+|\*)")
_RANGE_UNSAT = re.compile(r"bytes \*/(\d+)")


def check_url(url, allowed_hosts=ALLOWED_HOSTS, test_only_allow_http=False):
    """Raise :class:`NetworkError` unless ``url`` may be fetched."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise NetworkError("err.download.bad_url", url=url)
    schemes = ("https", "http") if test_only_allow_http else ("https",)
    if parts.scheme not in schemes or not host:
        raise NetworkError("err.download.not_https", url=url)
    if parts.username is not None or parts.password is not None:
        raise NetworkError("err.download.bad_url", url=url)
    if not test_only_allow_http and port not in (None, 443):
        raise NetworkError("err.download.bad_url", url=url)
    if host.lower() not in allowed_hosts:
        raise NetworkError("err.download.host_not_allowed", host=host)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts, allow_http):
        self.allowed_hosts, self.allow_http = allowed_hosts, allow_http

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.allowed_hosts, self.allow_http)
        return urllib.request.HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def _open(url, headers, timeout, allowed_hosts, allow_http):
    check_url(url, allowed_hosts, allow_http)
    opener = urllib.request.build_opener(_CheckedRedirect(allowed_hosts, allow_http))
    h = {"User-Agent": "server-boot-kit/" + __version__}
    h.update(headers)
    try:
        return opener.open(urllib.request.Request(url, headers=h), timeout=timeout)
    except NetworkError:
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 416:
            return exc
        exc.close()
        raise NetworkError("err.download.http", url=url, code=exc.code)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise NetworkError("err.download.failed", url=url, reason=exc.__class__.__name__)


def fetch_text(url, max_bytes=4 << 20, timeout=30, allowed_hosts=ALLOWED_HOSTS,
               test_only_allow_http=False):
    """Small text document (checksum file), capped at ``max_bytes``."""
    resp = _open(url, {}, timeout, allowed_hosts, test_only_allow_http)
    try:
        data = resp.read(max_bytes + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise NetworkError("err.download.failed", url=url, reason=exc.__class__.__name__)
    finally:
        resp.close()
    if len(data) > max_bytes:
        raise NetworkError("err.download.too_big", url=url)
    return data.decode("utf-8", "replace")


def download_file(url, dest, progress=None, timeout=30, allowed_hosts=ALLOWED_HOSTS,
                  test_only_allow_http=False, overwrite=False):
    """Download ``url`` to ``dest`` (via ``dest + '.part'``, resumed with a Range
    request when that file exists).  ``progress(done, total_or_None)`` is called
    after each chunk.  Returns the final size.
    """
    if os.path.exists(dest) and not overwrite:
        raise NetworkError("err.download.exists", path=dest)
    part = dest + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    hdr = {"Range": "bytes=%d-" % have} if have else {}
    resp = _open(url, hdr, timeout, allowed_hosts, test_only_allow_http)
    try:
        code = resp.getcode()
        if code == 416:                                   # range not satisfiable
            m = _RANGE_UNSAT.match(resp.headers.get("Content-Range", ""))
            if m and int(m.group(1)) == have:             # .part is already complete
                os.replace(part, dest)
                return have
            os.remove(part)
            resp.close()
            return download_file(url, dest, progress, timeout, allowed_hosts,
                                 test_only_allow_http, overwrite)
        if code == 206:
            m = _RANGE.match(resp.headers.get("Content-Range", ""))
            if not m or int(m.group(1)) != have:
                raise NetworkError("err.download.bad_range", url=url)
            total = int(m.group(3)) if m.group(3) != "*" else None
            mode = "ab"
        else:
            have = 0
            length = resp.headers.get("Content-Length")
            total = int(length) if length and length.isdigit() else None
            mode = "wb"
        done = have
        with open(part, mode) as fh:
            while True:
                try:
                    b = resp.read(CHUNK)
                except (OSError, http.client.HTTPException) as exc:
                    raise NetworkError("err.download.failed", url=url, reason=exc.__class__.__name__)
                if not b:
                    break
                fh.write(b)
                done += len(b)
                if progress:
                    progress(done, total)
        if total is not None and done != total:
            raise NetworkError("err.download.incomplete", url=url)   # .part kept for resume
    finally:
        resp.close()
    os.replace(part, dest)
    return done
