#!/usr/bin/env python3
"""GitHub Actions version: SiriLLM plugin backup + stocks rule merge.

Runs inside the checked-out loon-cn-rules repo; writes only on change; the
workflow commits/pushes. No PAT needed.

- backup/siri-llm.lpx  <- SirilLM/siri-llm Siri.LLM.lpx (verbatim)
- stocks.list          <- koo17173/rule-set BrokerFT.list + BrokerLB.list
                          + StocksHK.list, comments stripped, merged,
                          deduped, sorted (matches the current file format)

Any source fetch failure / obviously-invalid content: keep old files,
exit nonzero (Actions marks the run red). Both outputs are prepared in
memory first and written only if every source succeeded.
"""
import hashlib
import os
import pathlib
import sys
import sys
import urllib.request

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from js_selfhost import rewrite_js_refs

ROOT = pathlib.Path(os.environ.get("REPO_ROOT", ".")).resolve()
SIRI_URL = "https://raw.githubusercontent.com/SirilLM/siri-llm/main/Siri.LLM.lpx"
STOCKS_BASE = "https://raw.githubusercontent.com/koo17173/rule-set/main/"
STOCKS_SOURCES = ("BrokerFT", "BrokerLB", "StocksHK")
UA = {"User-Agent": "loon-backup-sync"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def write_if_changed(rel_path, data, label):
    target = ROOT / rel_path
    old = target.read_bytes() if target.exists() else b""
    if hashlib.sha256(old).hexdigest() == hashlib.sha256(data).hexdigest():
        print(f"UNCHANGED {label}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f"SYNCED {label} ({len(data)} bytes)")


def main():
    try:
        siri = fetch(SIRI_URL)
        if b"#!name=" not in siri[:500] or len(siri) < 1000:
            raise RuntimeError(f"siri-llm content looks invalid ({len(siri)} bytes)")
    except Exception as e:
        print(f"FAILED siri-llm: {e}; old backup kept")
        return 1

    merged = set()
    for name in STOCKS_SOURCES:
        try:
            text = fetch(STOCKS_BASE + name + ".list").decode("utf-8", "strict")
        except Exception as e:
            print(f"FAILED stocks source {name}: {e}; old stocks.list kept")
            return 1
        lines = [ln.strip() for ln in text.splitlines()
                 if ln.strip() and not ln.strip().startswith("#")]
        if len(lines) < 5:
            print(f"FAILED stocks source {name}: only {len(lines)} rules; old stocks.list kept")
            return 1
        merged.update(lines)
    if len(merged) < 100:
        print(f"FAILED stocks merge: only {len(merged)} rules (<100); old stocks.list kept")
        return 1
    stocks = ("\n".join(sorted(merged)) + "\n").encode()

    siri_text, n_js, js_failed = rewrite_js_refs(siri.decode("utf-8", "strict"), ROOT)
    print(f"js self-host: {n_js} refs point at own repo, "
          f"{len(js_failed)} mirror failures kept upstream")
    siri = siri_text.encode()
    write_if_changed("backup/siri-llm.lpx", siri, "backup/siri-llm.lpx")
    write_if_changed("stocks.list", stocks, f"stocks.list ({len(merged)} rules)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
