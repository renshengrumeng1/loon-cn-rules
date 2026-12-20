#!/usr/bin/env python3
"""Rewrite upstream .js references in a plugin to the user's own repo mirrors.

Shared by sync_fmz200.py / sync_siri_stocks.py (GitHub Actions, runs inside
the checked-out loon-cn-rules repo). Mapping lives next to this file in
js-mapping.json: {upstream_url: filename_in_backup/scripts/js/}.
New upstream .js URLs are downloaded into backup/scripts/js/ and added to
the mapping; download failures keep the original URL and are logged.
"""
import json
import pathlib
import re
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
MAPPING_PATH = HERE / "js-mapping.json"
OWN_PREFIX = "https://raw.githubusercontent.com/renshengrumeng1/loon-cn-rules/main/backup/scripts/js/"
JS_URL_RE = re.compile(r"https://[^\s\"'\)\]]+?\.js(?:\?[^\s\"'\)\]]*)?")


def _fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "loon-backup-sync"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _unique_name(url, taken):
    base = pathlib.PurePosixPath(urllib.parse.urlparse(url).path).name or "script.js"
    if base not in taken:
        return base
    parts = urllib.parse.urlparse(url).path.strip("/").split("/")
    for prefix in parts[:-1][::-1]:
        cand = f"{prefix}-{base}"
        if cand not in taken:
            return cand
    i = 2
    while f"{i}-{base}" in taken:
        i += 1
    return f"{i}-{base}"


def rewrite_js_refs(text, root):
    """Return (new_text, rewritten_count, failed_urls). root = repo root Path."""
    mapping = json.loads(MAPPING_PATH.read_text()) if MAPPING_PATH.exists() else {}
    js_dir = root / "backup" / "scripts" / "js"
    taken = set(mapping.values())
    if js_dir.exists():
        taken |= {p.name for p in js_dir.iterdir()}
    urls = sorted(set(JS_URL_RE.findall(text)))
    failed = []
    changed_mapping = False
    for url in urls:
        if url.startswith(OWN_PREFIX):
            continue
        # commented-out dead entries: leave untouched
        live = any(url in ln and not ln.lstrip().startswith("#")
                   for ln in text.splitlines())
        if not live:
            continue
        if url in mapping and not (js_dir / mapping[url]).exists():
            del mapping[url]  # mapping survived but mirror file lost; re-mirror
        if url not in mapping:
            try:
                data = _fetch(url)
                if len(data) < 10:
                    raise RuntimeError(f"too small ({len(data)} bytes)")
            except Exception as e:
                print(f"JS MIRROR FAILED {url}: {e}; keeping upstream URL")
                failed.append(url)
                continue
            name = _unique_name(url, taken)
            js_dir.mkdir(parents=True, exist_ok=True)
            (js_dir / name).write_bytes(data)
            mapping[url] = name
            taken.add(name)
            changed_mapping = True
            print(f"JS MIRRORED {url} -> backup/scripts/js/{name}")
        text = text.replace(url, OWN_PREFIX + mapping[url])
    if changed_mapping:
        MAPPING_PATH.write_text(json.dumps(mapping, ensure_ascii=False,
                                           indent=1, sort_keys=True) + "\n")
    rewritten = text.count(OWN_PREFIX)
    return text, rewritten, failed
