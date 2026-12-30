import http.server
import os
import re
import tempfile
import threading
import unittest

from . import helpers
from server_boot_kit import download
from server_boot_kit.errors import NetworkError

DATA = bytes(range(256)) * 400          # ~100 KB, deterministic


class Handler(http.server.BaseHTTPRequestHandler):
    cfg = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        cfg = self.server.cfg
        cfg.setdefault("requests", []).append((self.path, self.headers.get("Range")))
        if self.path == "/redir-ok":
            self.send_response(302)
            self.send_header("Location", "/file")
            self.end_headers()
        elif self.path == "/redir-evil":
            self.send_response(302)
            self.send_header("Location", "http://evil.example/file")
            self.end_headers()
        elif self.path == "/missing":
            self.send_error(404)
        elif self.path == "/trunc":
            self.send_response(200)
            self.send_header("Content-Length", str(len(DATA)))
            self.end_headers()
            self.wfile.write(DATA[:1000])
            self.wfile.flush()
            self.close_connection = True
        elif self.path == "/text":
            body = cfg.get("text", b"hello")
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/file":
            self.serve_file(cfg)
        else:
            self.send_error(404)

    def serve_file(self, cfg):
        rng = self.headers.get("Range")
        m = re.match(r"bytes=(\d+)-$", rng or "")
        if m and not cfg.get("ignore_range"):
            start = int(m.group(1))
            if start >= len(DATA):
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % len(DATA))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            first = cfg.get("wrong_start", start)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (first, len(DATA) - 1, len(DATA)))
            body = DATA[start:]
        else:
            self.send_response(200)
            body = DATA
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class DownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.srv.cfg = {}
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.srv.cfg.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest = os.path.join(self.tmp.name, "f.iso")

    def dl(self, path, **kw):
        kw.setdefault("allowed_hosts", ("127.0.0.1",))
        kw.setdefault("test_only_allow_http", True)
        return download.download_file(self.base + path, self.dest, **kw)

    def content(self, path=None):
        with open(path or self.dest, "rb") as fh:
            return fh.read()

    # ---- policy (no network involved) ----
    def test_https_only_by_default(self):
        with self.assertRaises(NetworkError) as cm:
            download.check_url("http://releases.ubuntu.com/x")
        self.assertEqual(cm.exception.key, "err.download.not_https")

    def test_host_must_be_allowlisted(self):
        with self.assertRaises(NetworkError) as cm:
            download.check_url("https://example.com/x")
        self.assertEqual(cm.exception.key, "err.download.host_not_allowed")

    def test_allowlisted_https_ok(self):
        download.check_url("https://releases.ubuntu.com/24.04/SHA256SUMS")

    def test_credentials_and_odd_ports_refused(self):
        for u in ("https://a:b@releases.ubuntu.com/", "https://releases.ubuntu.com:8080/"):
            with self.assertRaises(NetworkError):
                download.check_url(u)

    def test_local_server_refused_without_test_override(self):
        with self.assertRaises(NetworkError):
            download.download_file(self.base + "/file", self.dest)
        self.assertFalse(os.path.exists(self.dest))
        self.assertNotIn("requests", self.srv.cfg)       # refused before connecting

    def test_http_allowed_only_with_explicit_override_and_hostlist(self):
        with self.assertRaises(NetworkError) as cm:
            download.check_url(self.base + "/x", test_only_allow_http=True)   # default allow-list
        self.assertEqual(cm.exception.key, "err.download.host_not_allowed")

    # ---- transfers ----
    def test_plain_download_with_progress(self):
        seen = []
        n = self.dl("/file", progress=lambda d, t: seen.append((d, t)))
        self.assertEqual(n, len(DATA))
        self.assertEqual(self.content(), DATA)
        self.assertEqual(seen[-1], (len(DATA), len(DATA)))
        self.assertFalse(os.path.exists(self.dest + ".part"))

    def test_redirect_within_allowlist_followed(self):
        self.dl("/redir-ok")
        self.assertEqual(self.content(), DATA)

    def test_redirect_to_disallowed_host_refused(self):
        with self.assertRaises(NetworkError) as cm:
            self.dl("/redir-evil")
        self.assertEqual(cm.exception.key, "err.download.host_not_allowed")
        self.assertFalse(os.path.exists(self.dest))

    def test_http_error(self):
        with self.assertRaises(NetworkError) as cm:
            self.dl("/missing")
        self.assertEqual((cm.exception.key, cm.exception.params["code"]), ("err.download.http", 404))

    def test_resume_uses_range(self):
        with open(self.dest + ".part", "wb") as fh:
            fh.write(DATA[:5000])
        seen = []
        self.dl("/file", progress=lambda d, t: seen.append(d))
        self.assertEqual(self.content(), DATA)
        self.assertEqual(self.srv.cfg["requests"][-1][1], "bytes=5000-")
        self.assertGreater(seen[0], 5000)

    def test_server_ignoring_range_restarts(self):
        self.srv.cfg["ignore_range"] = True
        with open(self.dest + ".part", "wb") as fh:
            fh.write(b"garbage" * 10)
        self.dl("/file")
        self.assertEqual(self.content(), DATA)

    def test_wrong_content_range_refused(self):
        self.srv.cfg["wrong_start"] = 0
        with open(self.dest + ".part", "wb") as fh:
            fh.write(DATA[:100])
        with self.assertRaises(NetworkError) as cm:
            self.dl("/file")
        self.assertEqual(cm.exception.key, "err.download.bad_range")

    def test_complete_part_file_accepted_on_416(self):
        with open(self.dest + ".part", "wb") as fh:
            fh.write(DATA)
        self.assertEqual(self.dl("/file"), len(DATA))
        self.assertEqual(self.content(), DATA)

    def test_oversized_part_file_restarts_on_416(self):
        with open(self.dest + ".part", "wb") as fh:
            fh.write(DATA + b"extra")
        self.dl("/file")
        self.assertEqual(self.content(), DATA)

    def test_truncated_transfer_keeps_part_for_resume(self):
        with self.assertRaises(NetworkError) as cm:
            self.dl("/trunc")
        self.assertEqual(cm.exception.key, "err.download.incomplete")
        self.assertEqual(os.path.getsize(self.dest + ".part"), 1000)
        self.assertFalse(os.path.exists(self.dest))

    def test_existing_destination_not_overwritten(self):
        with open(self.dest, "wb") as fh:
            fh.write(b"mine")
        with self.assertRaises(NetworkError) as cm:
            self.dl("/file")
        self.assertEqual(cm.exception.key, "err.download.exists")
        self.assertEqual(self.content(), b"mine")
        self.dl("/file", overwrite=True)
        self.assertEqual(self.content(), DATA)

    def test_fetch_text(self):
        self.srv.cfg["text"] = "abc é".encode()
        t = download.fetch_text(self.base + "/text", allowed_hosts=("127.0.0.1",), test_only_allow_http=True)
        self.assertEqual(t, "abc é")

    def test_fetch_text_size_cap(self):
        self.srv.cfg["text"] = b"x" * 100
        with self.assertRaises(NetworkError) as cm:
            download.fetch_text(self.base + "/text", max_bytes=10, allowed_hosts=("127.0.0.1",),
                                test_only_allow_http=True)
        self.assertEqual(cm.exception.key, "err.download.too_big")

    def test_connection_refused_is_network_error(self):
        with self.assertRaises(NetworkError):
            download.fetch_text("http://127.0.0.1:1/x", allowed_hosts=("127.0.0.1",),
                                test_only_allow_http=True, timeout=2)


if __name__ == "__main__":
    unittest.main()
