#!/usr/bin/env python3
"""GitHub Actions version: sync Blockads module + kelee scripts into repo tree.

Runs inside the checked-out loon-cn-rules repo; writes files under backup/
and the workflow commits/pushes if anything changed. No PAT needed
(GITHUB_TOKEN via actions/checkout).

kelee.one blocks some egress IPs with 403: try kelee direct first (Actions
runners may pass), fall back to kobelalala mirror, then bunizao flat mirror.
Zip refs: kelee direct, then luestr/ProxyResource.
"""
import hashlib, json, os, pathlib, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(os.environ.get("REPO_ROOT", ".")).resolve()
BACKUP = ROOT / "backup"
MODULE_URL = "https://raw.githubusercontent.com/thNylHx/Tools/refs/heads/main/Surge/Module/Blockads.sgmodule"
MIRROR = "https://raw.githubusercontent.com/kobelalala/adblock-scripts/main/Resource/kelee/"
MIRROR2 = "https://raw.githubusercontent.com/bunizao/Mirrored/main/Chores/js/"
ZIP_SRC = "https://raw.githubusercontent.com/luestr/ProxyResource/main/Resource/Zip/"
REPO_RAW = "https://raw.githubusercontent.com/renshengrumeng1/loon-cn-rules/main/backup/"
UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"}

def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()

def sha(b): return hashlib.sha256(b).hexdigest()

changed = []
def write_if_changed(path, data, label):
    if path.exists() and sha(path.read_bytes()) == sha(data):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    changed.append(label)

def main():
    errors = []
    try:
        mod = fetch(MODULE_URL)
        if b"#!name" not in mod[:200] or len(mod) < 10000:
            raise RuntimeError("module content looks wrong")
    except Exception as e:
        print(f"FAIL module fetch: {e}; old backup kept"); return 1
    write_if_changed(BACKUP / "Blockads.sgmodule", mod, "Blockads.sgmodule")
    text = mod.decode("utf-8", "replace")
    urls = sorted(set(re.findall(r"script-path=(https://kelee\.one/Resource/JavaScript/[^,\s]+)", text))
                  | set(re.findall(r'data="(https://kelee\.one/Resource/JavaScript/[^"]+)"', text)))
    zip_urls = sorted(set(re.findall(r"https://kelee\.one/Resource/Zip/([^\s\"'\\]+\.zip)", text)))

    def get(u):
        rel = u.split("Resource/JavaScript/")[1]
        last = None
        for src in (u, MIRROR + "JavaScript/" + rel, MIRROR2 + rel.split("/")[-1]):
            try:
                d = fetch(src)
                if len(d) < 50 or d.lstrip().startswith(b"<!DOCTYPE"):
                    last = "bad content"; continue
                return rel, d, src
            except Exception as e:
                last = str(e)
        return rel, None, last

    with ThreadPoolExecutor(16) as ex:
        results = list(ex.map(get, urls))
    manifest = []
    for rel, data, src in results:
        if data is None:
            errors.append(f"{rel}: {src}"); continue
        manifest.append({"kelee_url": "https://kelee.one/Resource/JavaScript/" + rel,
                         "mirror": src, "path": "backup/kelee-scripts/" + rel,
                         "bytes": len(data), "sha256": sha(data)})
        write_if_changed(BACKUP / "kelee-scripts" / rel, data, rel)
    for rel in zip_urls:
        data, src, last = None, None, None
        for cand in ("https://kelee.one/Resource/Zip/" + rel, ZIP_SRC + rel):
            try:
                d = fetch(cand)
                if len(d) < 1000:
                    last = "zip too small"; continue
                data, src = d, cand; break
            except Exception as e:
                last = str(e)
        if data is None:
            errors.append(f"zip {rel}: {last}"); continue
        manifest.append({"kelee_url": "https://kelee.one/Resource/Zip/" + rel,
                         "mirror": src, "path": "backup/kelee-zip/" + rel,
                         "bytes": len(data), "sha256": sha(data),
                         "md5": hashlib.md5(data).hexdigest()})
        write_if_changed(BACKUP / "kelee-zip" / rel, data, "zip/" + rel)

    man = json.dumps(manifest, ensure_ascii=False, indent=1).encode()
    write_if_changed(BACKUP / "kelee-scripts" / "manifest.json", man, "manifest.json")
    sh = re.sub(r"script-path=(https://kelee\.one/Resource/JavaScript/[^,\s]+)",
                lambda m: "script-path=" + REPO_RAW + "kelee-scripts/" + m.group(1).split("Resource/JavaScript/")[1], text)
    sh = re.sub(r'data="https://kelee\.one/Resource/JavaScript/([^"]+)"',
                lambda m: 'data="' + REPO_RAW + "kelee-scripts/" + m.group(1) + '"', sh)
    sh = re.sub(r"https://kelee\.one/Resource/Zip/([^\s\"'\\]+\.zip)",
                lambda m: REPO_RAW + "kelee-zip/" + m.group(1), sh)
    left = sorted(set(re.findall(r"https://kelee\.one[^\s\"',\\]*", sh)))
    if left:
        errors.append(f"selfhosted still references kelee: {left}")
    write_if_changed(BACKUP / "Blockads-selfhosted.sgmodule", sh.encode(), "Blockads-selfhosted.sgmodule")
    direct = sum(1 for m in manifest if m["mirror"].startswith("https://kelee.one"))
    print(f"ok scripts={len(manifest)}/{len(urls)} kelee_direct={direct} changed={len(changed)} {changed[:10]} errors={errors}")
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())
