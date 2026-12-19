"""Check initial scripts and styles against a local preview server."""
import argparse
from html.parser import HTMLParser
import json
import sys
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

MAX_HTML = 2 * 1024 * 1024
TYPES = {
    "javascript": {"text/javascript", "application/javascript", "application/ecmascript",
                   "text/ecmascript", "application/x-javascript"},
    "css": {"text/css"},
}

class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.base = None
        self.assets = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base" and self.base is None and a.get("href") is not None:
            self.base = a["href"]
        if tag == "script" and a.get("src"):
            kind = (a.get("type") or "").strip().lower().split(";", 1)[0].strip()
            if not kind or kind == "module" or kind in TYPES["javascript"]:
                self.assets.append(("javascript", a["src"]))
        if tag == "link" and a.get("href"):
            rel = (a.get("rel") or "").lower().split()
            if "stylesheet" in rel:
                self.assets.append(("css", a["href"]))
            elif "modulepreload" in rel:
                self.assets.append(("javascript", a["href"]))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def origin(url):
    u = urlsplit(url)
    if not u.hostname or u.username is not None or u.password is not None:
        return None
    return u.scheme, u.hostname, u.port or (443 if u.scheme == "https" else 80)

def checked_origin(url):
    u = urlsplit(url)
    o = origin(url)
    if not o or o[0] != "http" or o[1] not in {"127.0.0.1", "::1"} or u.fragment:
        raise ValueError("pass a literal HTTP loopback page URL without credentials or fragment")
    return o

def fetch(opener, url, body_limit):
    try:
        with opener.open(url, timeout=5) as f:
            return f.status, f.headers.get_content_type() if f.headers.get("Content-Type") else None, f.read(body_limit)
    except HTTPError as e:
        with e:
            return e.code, e.headers.get_content_type() if e.headers.get("Content-Type") else None, b""

def inspect(page):
    local = checked_origin(page)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    report = {"page": page, "checked": [], "skipped": [], "page_error": None}
    try:
        status, typ, html = fetch(opener, page, MAX_HTML + 1)
        if status != 200 or typ != "text/html" or len(html) > MAX_HTML:
            raise ValueError(f"expected HTTP 200 text/html (max 2 MiB); got HTTP {status}, {typ}, {len(html)} bytes read")
    except (OSError, ValueError) as e:
        report["page_error"] = str(e)
        return report
    doc = Document()
    doc.feed(html.decode("utf-8", errors="replace"))
    doc.close()
    try:
        base = urljoin(page, doc.base) if doc.base is not None else page
    except ValueError as e:
        report["page_error"] = f"invalid HTML base: {e}"
        return report
    seen = set()
    for kind, ref in doc.assets:
        try:
            url = urljoin(base, ref).split("#", 1)[0]
            same = origin(url) == local
        except ValueError:
            url, same = ref, False
        if (kind, url) in seen:
            continue
        seen.add((kind, url))
        if not same:
            report["skipped"].append({"source": ref, "url": url, "reason": "not a same-origin HTTP asset"})
            continue
        row = {"kind": kind, "source": ref, "url": url, "status": None, "content_type": None, "error": None}
        try:
            status, typ, sample = fetch(opener, url, 512)
            row.update(status=status, content_type=typ)
            if status != 200:
                row["error"] = f"expected HTTP 200, got {status}"
            elif typ == "text/html" or sample.lstrip().lower().startswith((b"<!doctype html", b"<html")):
                row["error"] = "received HTML instead of an asset (check SPA fallback, base path and deployed files)"
            elif typ not in TYPES[kind]:
                row["error"] = f"expected {kind} MIME type, got {typ or 'no Content-Type'}"
            elif not sample:
                row["error"] = "empty asset body"
        except (OSError, ValueError) as e:
            row["error"] = str(e)
        report["checked"].append(row)
    if not report["checked"]:
        report["page_error"] = "no same-origin initial scripts or styles were checked"
    return report

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("page", nargs="+", help="initial page URL(s) on a literal HTTP loopback origin")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        for page in args.page:
            checked_origin(page)
    except ValueError as e:
        p.error(str(e))
    reports = [inspect(page) for page in args.page]
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        for report in reports:
            print(report["page"])
            if report["page_error"]:
                print("  FAIL:", report["page_error"])
            for row in report["checked"]:
                result = f'FAIL: {row["error"]}' if row["error"] else "OK"
                print(f'  {result} | {row["url"]} | HTTP {row["status"]} | {row["content_type"]}')
            for row in report["skipped"]:
                print(f'  SKIP | {row["url"]} | {row["reason"]}')
    return int(any(r["page_error"] or any(a["error"] for a in r["checked"]) for r in reports))

if __name__ == "__main__":
    sys.exit(main())
