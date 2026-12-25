#!/usr/bin/env python3
"""Verify external links and local assets referenced by the profile README.

Stdlib only. Runs locally or in GitHub Actions; writes a summary to
GITHUB_STEP_SUMMARY when that environment variable is set.
"""

from __future__ import annotations

import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
USER_AGENT = "Mozilla/5.0 (compatible; gtopia-link-check/1.0; +https://github.com/gtopia/gtopia)"
TIMEOUT = 15
RETRYABLE = {429, 500, 502, 503, 504}
# Sites that reject datacenter/CI traffic with 403 although the URL is valid for browsers.
BOT_PROTECTED_HOSTS = {"www.npmjs.com", "npmjs.com"}


def extract_targets(text: str) -> tuple[set[str], set[str]]:
    external: set[str] = set()
    local: set[str] = set()
    for raw in re.findall(r"https?://[^\s)\"'>]+", text):
        url = raw.rstrip(".,;:")
        if url.startswith(("http://", "https://")):
            external.add(url)
    for raw in re.findall(r"(?:src|srcset|href)=\"(\./[^\"]+)\"", text):
        local.add(raw.split()[0])
    return external, local


def check_url(url: str) -> tuple[bool, str]:
    host = urllib.parse.urlparse(url).hostname or ""
    last = ""
    for attempt in range(2):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return True, f"OK ({response.status})"
        except urllib.error.HTTPError as error:
            last = f"HTTP {error.code}"
            if error.code == 403 and host in BOT_PROTECTED_HOSTS:
                return True, "OK (bot-protected, skipped)"
            if error.code not in RETRYABLE:
                return False, last
        except Exception as error:  # noqa: BLE001 - network errors are reported, not raised
            last = str(error)[:120]
        if attempt == 0:
            time.sleep(1)
    return False, last


def main() -> int:
    with open(README, encoding="utf-8") as handle:
        text = handle.read()

    external, local = extract_targets(text)
    failures: list[str] = []
    rows = ["| Target | Status |", "| --- | --- |"]

    for path in sorted(local):
        rel = path[2:] if path.startswith("./") else path
        ok = os.path.isfile(os.path.join(ROOT, rel))
        rows.append(f"| `{path}` | {'OK' if ok else 'MISSING'} |")
        if not ok:
            failures.append(path)

    for url in sorted(external):
        ok, status = check_url(url)
        rows.append(f"| {url} | {status} |")
        if not ok:
            failures.append(url)

    report = "\n".join(rows) + "\n"
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write("## Profile README link check\n\n" + report)
    print(report, end="")

    if failures:
        print(f"\n{len(failures)} broken target(s):", file=sys.stderr)
        for item in failures:
            print(f" - {item}", file=sys.stderr)
        return 1
    print(f"All {len(external) + len(local)} links and assets OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
