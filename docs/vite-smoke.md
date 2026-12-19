# Reproduce the fallback with Vite

Run this in a disposable Vite project that already has Vite installed, not in a real
deployment. Give it an HTML entry with a module script and build a nested base:

```sh
npx --no-install vite build --base /portal/
npx --no-install vite preview --base /portal/ --host 127.0.0.1 --port 4173 --strictPort
```

In a second shell run `python /path/to/asset_sentry.py http://127.0.0.1:4173/portal/`.
It should exit 0 and report HTTP 200 with a JavaScript MIME type.

Temporarily rename the generated entry JavaScript under the disposable project's
`dist/assets/`, without editing the HTML. Re-run the same command. Vite's SPA fallback
can return the HTML document for that exact asset URL: Asset Sentry should now report
HTTP 200, `text/html`, the missing asset URL, and exit 1. Restore the original name and
stop the preview when finished.

Verified on Windows using Vite 7.3.8, a freshly built minimal app, and the same URL
before and after renaming the file. This tests Vite's HTTP preview, not Tauri's custom
protocol and not a production host.
