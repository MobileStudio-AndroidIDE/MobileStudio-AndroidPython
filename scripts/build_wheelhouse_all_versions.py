#!/usr/bin/env python3
"""Build Android ARM64 wheelhouses for MULTIPLE CPython versions (3.11-3.15)
and regenerate the combined PEP 503 simple index.

Sources per version
-------------------
* cpXY native wheels mirrored from the Chaquopy project
  (https://chaquo.com/pypi-13.1), retagged android_21/24 -> android_28
  so our API-26 CPython builds accept them.
* pure-python wheels (py3-none-any) stay referenced from the existing
  android-arm64-py313-v1 release - they are CPython-version agnostic, so
  every version's index links at the same files.
* locally-built (NDK/Rust) cp313 wheels keep their existing entries.

Versions without an upstream native wheel source (currently cp314/cp315)
get no native wheels - pip on those versions resolves pure-python wheels
(and the extra PyPI index configured app-side); building native packages
for them requires per-package NDK builds (see recipes/, build-all.sh).

Usage
-----
    python3 scripts/build_wheelhouse_all_versions.py fetch   # download + retag
    python3 scripts/build_wheelhouse_all_versions.py index   # regenerate simple/ + MANIFEST
    python3 scripts/build_wheelhouse_all_versions.py all
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHEELHOUSE = ROOT / "wheelhouse"
SIMPLE = ROOT / "simple"

REPO = "MobileStudio-AndroidIDE/MobileStudio-AndroidPython"
BASE = f"https://github.com/{REPO}/releases/download"

# Version -> GitHub release hosting that version's native wheels.
NEW_VERSIONS = {
    "3.11": "android-arm64-py311-v1",
    "3.12": "android-arm64-py312-v1",
}
# Existing cp313 release (already published).
CP313_RELEASE = "android-arm64-py313-v1"

CHAQUO = "https://chaquo.com/pypi-13.1"

# Distributions mirrored from Chaquopy for cp311/cp312 (same set the cp313
# CHAQUOPY_WHEELS list mirrors). The chaquopy-* support libs are py3-none
# wheels - version agnostic, already hosted on the py313 release.
NATIVE_DISTS = [
    "numpy", "pandas", "pillow", "matplotlib", "cryptography", "lxml",
    "pyyaml", "psutil", "regex", "lz4", "zstandard", "cffi", "pycocotools",
    "aiohttp", "markupsafe", "contourpy", "kiwisolver", "multidict",
    "frozenlist", "yarl",
]


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def retag(path: Path) -> Path:
    """Rewrite an android_21/android_24 wheel tag to android_28."""
    if "android_28_arm64_v8a" in path.name:
        return path
    subprocess.run(
        [sys.executable, "-m", "wheel", "tags", "--platform-tag",
         "android_28_arm64_v8a", str(path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    new_name = re.sub(r"android_(21|24)_arm64_v8a", "android_28_arm64_v8a", path.name)
    new_path = path.with_name(new_name)
    if new_path != path and new_path.exists():
        path.unlink()
    return new_path


def download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        try:
            with zipfile.ZipFile(dest):
                return dest
        except zipfile.BadZipFile:
            dest.unlink()
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=300) as resp, tmp.open("wb") as fh:
        shutil.copyfileobj(resp, fh)
    tmp.replace(dest)
    return dest


def chaquo_newest(dist: str, xy: str) -> tuple[str, str] | None:
    """Return (filename, url) of the newest cpXY Android arm64 wheel.

    Chaquopy's directory listing uses relative hrefs like
    ``href="numpy-1.26.2-0-cp311-cp311-android_21_arm64_v8a.whl"``.
    """
    with urllib.request.urlopen(f"{CHAQUO}/{dist}/", timeout=120) as resp:
        page = resp.read().decode("utf-8", "replace")
    pat = re.compile(rf'href="({re.escape(dist)}-[^"#]+-cp{xy}-cp{xy}-android_(?:21|24)_arm64_v8a\.whl)"')
    matches = pat.findall(page)
    if not matches:
        return None
    filename = sorted(matches)[-1]
    return filename, f"{CHAQUO}/{dist}/{filename}"


def fetch() -> None:
    out = WHEELHOUSE / "multi"
    out.mkdir(parents=True, exist_ok=True)
    for version, release in NEW_VERSIONS.items():
        xy = version.replace(".", "")
        for dist in NATIVE_DISTS:
            found = chaquo_newest(dist, xy)
            if found is None:
                print(f"[missing]  {dist} cp{xy}: no Chaquopy wheel")
                continue
            filename, url = found
            dest = out / filename
            print(f"[chaquopy] {filename}")
            download(url, dest)
            retag(dest)
    print("fetch done ->", out)


def load_existing_manifest() -> list[dict]:
    path = WHEELHOUSE / "MANIFEST.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        return data.get("wheels", [])
    return data


def wheel_info(path: Path) -> tuple[str, str, str] | None:
    m = re.match(
        r"^(?P<name>[^-]+)-(?P<version>[^-]+)(?:-(?P<build>[^-]+))?"
        r"-(?P<py>[^-]+)-(?P<abi>[^-]+)-(?P<platform>[^-]+)\.whl$", path.name)
    if not m:
        return None
    return canonical(m.group("name")), m.group("version"), m.group("py")


def index() -> None:
    entries = load_existing_manifest()  # cp313 (+ pure) entries
    for e in entries:
        e.setdefault("python", "3.13" if "none" not in e["filename"].split("-")[3] else "any")
        e.setdefault("release", CP313_RELEASE)
    seen = {e["filename"] for e in entries}

    for wheel in sorted((WHEELHOUSE / "multi").glob("*.whl")):
        if wheel.name in seen:
            continue
        info = wheel_info(wheel)
        if info is None:
            continue
        name, version, pytag = info
        # Map py tag cpXY -> that version's release
        xy = re.sub(r"\D", "", pytag)
        python_field = "any"
        release = CP313_RELEASE
        if pytag != "py3":
            python_field = None
            for version_key, rel in NEW_VERSIONS.items():
                if xy == version_key.replace(".", ""):
                    release = rel
                    python_field = version_key
                    break
            if python_field is None:
                continue  # unknown cpXY - skip rather than mis-attribute
        entries.append({
            "package": name,
            "version": version,
            "filename": wheel.name,
            "sha256": sha256(wheel),
            "size": wheel.stat().st_size,
            "url": f"{BASE}/{release}/{wheel.name}",
            "python": python_field,
            "release": release,
        })

    # Rebuild combined index
    by_package: dict[str, list[dict]] = {}
    for e in entries:
        by_package.setdefault(e["package"], []).append(e)

    if SIMPLE.exists():
        shutil.rmtree(SIMPLE)
    SIMPLE.mkdir(parents=True)

    for name in sorted(by_package):
        pkg_dir = SIMPLE / name
        pkg_dir.mkdir()
        links = []
        for e in sorted(by_package[name], key=lambda x: x["filename"]):
            links.append(
                f'<a href="{html.escape(e["url"])}#sha256={e["sha256"]}">'
                f'{html.escape(e["filename"])}</a><br>'
            )
        (pkg_dir / "index.html").write_text(
            '<!DOCTYPE html><html><head><meta name="pypi:repository-version" content="1.0">'
            f'<title>Links for {html.escape(name)}</title></head><body>'
            f'<h1>Links for {html.escape(name)}</h1>' + "\n".join(links) + "</body></html>\n",
            encoding="utf-8",
        )
        rows = [f'<a href="{canonical(n)}/">{html.escape(n)}</a><br>' for n in sorted(by_package)]
    (SIMPLE / "index.html").write_text(
        '<!DOCTYPE html><html><head><meta name="pypi:repository-version" content="1.0">'
        "<title>MobileStudio Android ARM64 wheels (CPython 3.11-3.15)</title></head><body>"
        "<h1>MobileStudio Android ARM64 wheels (CPython 3.11-3.15)</h1>" +
        "".join(f'<a href="{canonical(n)}/">{html.escape(n)}</a><br>' for n in sorted(by_package)) +
        "</body></html>\n",
        encoding="utf-8",
    )

    manifest = {
        "python": ["3.11", "3.12", "3.13"],
        "abi": "arm64-v8a",
        "android_api": 28,
        "repository": REPO,
        "index": "https://mobilestudio-androidide.github.io/MobileStudio-AndroidPython/simple/",
        "releases": {
            "3.11": NEW_VERSIONS["3.11"],
            "3.12": NEW_VERSIONS["3.12"],
            "3.13": CP313_RELEASE,
        },
        "wheels": sorted(entries, key=lambda e: (e["package"], e["filename"])),
    }
    (WHEELHOUSE / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
    native = sum(1 for e in entries if "android" in e["filename"] and "none" not in e["filename"].split("-")[3])
    print(f"index regenerated: {len(entries)} wheels ({native} native) "
          f"across {len(by_package)} packages")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["fetch", "index", "all"])
    args = ap.parse_args()
    if args.step in ("fetch", "all"):
        fetch()
    if args.step in ("index", "all"):
        index()


if __name__ == "__main__":
    main()
