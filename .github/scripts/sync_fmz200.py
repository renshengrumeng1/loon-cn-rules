#!/usr/bin/env python3
"""GitHub Actions version: sync fmz200 blockAds.plugin + rejectAd.list backup.

Runs inside the checked-out loon-cn-rules repo; writes backup/blockAds.plugin
and backup/rejectAd.list only when content changed; the workflow commits and
pushes. No PAT needed (GITHUB_TOKEN via actions/checkout).

Rules (2026-12-15 user-approved, same as the Muse cron version):
- Fetch upstream; if upstream is gone/unreachable/invalid, keep old backup,
  exit nonzero (Actions marks the run red).
- Verify every external script URL referenced by the plugin; comment out
  entries whose script returns 404/410 (dead source), rewrite
  github.com/.../raw/... script URLs to direct raw.githubusercontent.com
  URLs, point #!raw-url at the backup itself.
- Transient errors (timeout/5xx/403) abort without writing anything.
"""
import concurrent.futures
import hashlib
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from js_selfhost import rewrite_js_refs

ROOT = pathlib.Path(os.environ.get("REPO_ROOT", ".")).resolve()

FILES = [
    {
        "name": "blockAds.plugin",
        "upstream": "https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/plugin/blockAds.plugin",
        "backup_path": "backup/blockAds.plugin",
        "marker": "#!name=广告拦截",
    },
    {
        "name": "rejectAd.list",
        "upstream": "https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/rule/rejectAd.list",
        "backup_path": "backup/rejectAd.list",
        "marker": "#!name=广告拦截合集-规则",
    },
]
BACKUP_RAW = "https://raw.githubusercontent.com/renshengrumeng1/loon-cn-rules/main/backup/{name}"


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "loon-backup-sync"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def head_status(url):
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "loon-backup-sync"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return e.code
            if attempt == 0:
                time.sleep(3)
                continue
            return e.code
        except Exception:
            if attempt == 0:
                time.sleep(3)
                continue
            return 0
    return 0


def transform_plugin(text):
    # github.com/<owner>/<repo>/raw/<branch>/<path> -> raw.githubusercontent.com/...
    text = re.sub(r"https://github\.com/([^/]+)/([^/]+)/raw/",
                  r"https://raw.githubusercontent.com/\1/\2/", text)
    urls = sorted(set(re.findall(r'script\("(https://[^"]+)"', text)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        statuses = dict(zip(urls, ex.map(head_status, urls)))
    dead = [u for u, s in statuses.items() if s in (404, 410)]
    bad = {u: s for u, s in statuses.items() if s not in (200, 404, 410)}
    if bad:
        raise RuntimeError(f"script check inconclusive, aborting: {bad}")
    if dead:
        lines = []
        for ln in text.splitlines():
            if any(u in ln for u in dead) and not ln.lstrip().startswith("#"):
                lines.append("# [backup sync] script source dead (404), entry disabled")
            else:
                lines.append(ln)
        text = "\n".join(lines) + "\n"
    return text, len(urls), dead


def main():
    # Build both files fully in memory first; write only if everything
    # succeeded, so a failure never leaves a half-synced backup.
    prepared = []
    for f in FILES:
        try:
            raw = fetch(f["upstream"])
        except Exception as e:
            print(f"FAILED {f['name']}: upstream fetch error: {e}; old backup kept")
            return 1
        text = raw.decode("utf-8", errors="strict")
        if f["marker"] not in text or len(raw) < 10000:
            print(f"FAILED {f['name']}: upstream content looks invalid "
                  f"({len(raw)} bytes); old backup kept")
            return 1
        date_m = re.search(r"#!date=([^\n]+)", text)
        upstream_date = date_m.group(1).strip() if date_m else "unknown"
        dead = []
        if f["name"] == "blockAds.plugin":
            try:
                text, n_scripts, dead = transform_plugin(text)
            except RuntimeError as e:
                print(f"FAILED {f['name']}: {e}; old backup kept")
                return 1
        if f["name"] == "blockAds.plugin":
            text, n_js, js_failed = rewrite_js_refs(text, ROOT)
            print(f"js self-host: {n_js} refs point at own repo, "
                  f"{len(js_failed)} mirror failures kept upstream")
        # point update URL at the backup itself
        text = re.sub(r"(?m)^#!raw-url=.*$",
                      "#!raw-url=" + BACKUP_RAW.format(name=f["name"]), text)
        prepared.append((f, text.encode("utf-8"), upstream_date, dead))

    for f, new_bytes, upstream_date, dead in prepared:
        target = ROOT / f["backup_path"]
        old_bytes = target.read_bytes() if target.exists() else b""
        if hashlib.sha256(new_bytes).hexdigest() == hashlib.sha256(old_bytes).hexdigest():
            print(f"UNCHANGED {f['name']} upstream_date={upstream_date}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(new_bytes)
        print(f"SYNCED {f['name']} upstream_date={upstream_date} "
              f"dead_scripts_dropped={len(dead)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
