import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import threading
import unittest

CLI = Path(__file__).resolve().parents[1] / "asset_sentry.py"

class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requested.append(self.path)
        index = b'<!doctype html><script type="module" src="/wrong/app.js"></script>'
        entries = {
            "/portal/deep": (200, "text/html", b'<base href="/portal/"><script type="module" src="app.js#one"></script><link rel="modulepreload" href="app.js"><link rel="stylesheet" href="app.css"><script src="https://example.invalid/analytics.js"></script>'),
            "/portal/app.js": (200, "application/javascript", b"export {};"),
            "/portal/app.css": (200, "text/css", b"body {}"),
            "/redirect-page": (200, "text/html", b'<script src="/redirect.js"></script>'),
            "/redirect.js": (302, "text/plain", b""),
            "/empty": (200, "text/html", b"<h1>Empty</h1>"),
            "/wrong-mime": (200, "text/html", b'<link rel="stylesheet" href="/portal/app.js">'),
            "/mislabelled": (200, "text/html", b'<script src="/fake.js"></script>'),
            "/fake.js": (200, "text/javascript", b"<!DOCTYPE HTML><title>fallback</title>"),
            "/no-type": (200, "text/html", b'<script src="/bare.js"></script>'),
            "/bare.js": (200, None, b"console.log(1)"),
            "/empty-asset": (200, "text/html", b'<script src="/empty.js"></script>'),
            "/empty.js": (200, "text/javascript", b""),
        }
        status, typ, body = entries.get(self.path, (200, "text/html", index))
        self.send_response(status)
        if typ:
            self.send_header("Content-Type", typ)
        if status == 302:
            self.send_header("Location", "/should-not-follow")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Preview)
        cls.server.requested = []
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def run_pages(self, *paths):
        urls = [f"http://127.0.0.1:{self.server.server_port}{p}" for p in paths]
        proc = subprocess.run([sys.executable, str(CLI), "--json", *urls], capture_output=True, text=True, timeout=15)
        return proc.returncode, json.loads(proc.stdout)

    def test_nested_base_and_external_skip(self):
        status, (report,) = self.run_pages("/portal/deep")
        self.assertEqual(status, 0)
        self.assertEqual([a["kind"] for a in report["checked"]], ["javascript", "css"])
        self.assertEqual(len(report["skipped"]), 1)

    def test_fallback_really_returns_200_html_and_fails(self):
        status, (good, bad) = self.run_pages("/portal/deep", "/")
        self.assertEqual(status, 1)
        self.assertFalse(any(a["error"] for a in good["checked"]))
        asset, = bad["checked"]
        self.assertEqual((asset["status"], asset["content_type"]), (200, "text/html"))
        self.assertIn("/wrong/app.js", asset["url"])
        self.assertIn("SPA fallback", asset["error"])

    def test_wrong_or_missing_mime_and_empty_body(self):
        status, reports = self.run_pages("/wrong-mime", "/no-type", "/empty-asset")
        self.assertEqual(status, 1)
        self.assertIn("expected css", reports[0]["checked"][0]["error"])
        self.assertIn("no Content-Type", reports[1]["checked"][0]["error"])
        self.assertIn("empty asset", reports[2]["checked"][0]["error"])

    def test_html_mislabelled_as_script(self):
        status, (report,) = self.run_pages("/mislabelled")
        self.assertEqual(status, 1)
        self.assertIn("received HTML", report["checked"][0]["error"])

    def test_redirect_is_reported_not_followed(self):
        status, (report,) = self.run_pages("/redirect-page")
        self.assertEqual(status, 1)
        self.assertEqual(report["checked"][0]["status"], 302)
        self.assertNotIn("/should-not-follow", self.server.requested)

    def test_no_assets_is_not_a_pass(self):
        status, (report,) = self.run_pages("/empty")
        self.assertEqual(status, 1)
        self.assertIn("no same-origin", report["page_error"])

    def test_production_url_rejected(self):
        proc = subprocess.run([sys.executable, str(CLI), "https://example.invalid/"],
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("loopback", proc.stderr)

if __name__ == "__main__":
    unittest.main()
