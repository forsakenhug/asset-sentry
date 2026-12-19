# Asset Sentry

A local build can return HTTP 200 for a missing JavaScript file: a SPA fallback sends
`index.html` instead. Asset Sentry tells you which page referenced which URL, what came
back, and why the check failed.

Start **your built app's preview server**, with the same base path and routing rules
you expect to ship. Then run (Python 3.10+, no dependencies):

```sh
python asset_sentry.py http://127.0.0.1:4173/portal/ http://127.0.0.1:4173/portal/settings
python asset_sentry.py --json http://127.0.0.1:4173/portal/
```

```text
http://127.0.0.1:4173/portal/
  FAIL: received HTML instead of an asset (check SPA fallback, base path and deployed files) | http://127.0.0.1:4173/assets/app.js | HTTP 200 | text/html
```

It parses the initial HTML (including its first base href), checks same-origin external
script, modulepreload and stylesheet URLs, and reports HTTP status, MIME and empty
responses. Exit 0 means the checked URLs passed; 1 means a page or asset failed, including
no same-origin assets checked; 2 means invalid arguments. Other origins are listed but
never requested. No redirects, proxies, credentials, or non-loopback targets.

This does not execute JavaScript, resolve module imports/CSS dependencies, check lazy
chunks, or prove behavior in a desktop protocol or production browser. A passing result
only covers references the supplied pages list directly. Re-run against each interesting
deep link. A local server that differs from the shipped router can give different results.

```sh
python -m unittest discover -s tests -v
```

[Reproduce the failure in a built Vite preview](docs/vite-smoke.md).
