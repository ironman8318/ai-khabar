"""Puts every site in sites.json into one folder, _site, which GitHub Pages publishes.

Each entry copies sites/<folder>/site to _site/<path>. An empty path is the front page.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def assemble(out):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    # The front page goes first, so a clash with a later site is caught below.
    for site in sorted(json.loads((ROOT / "sites.json").read_text(encoding="utf-8")), key=lambda s: s["path"]):
        src, dest = ROOT / "sites" / site["folder"] / "site", out / site["path"]
        if not (src / "index.html").is_file():
            sys.exit(f"{src} has no index.html")
        if site["path"] and dest.exists():
            sys.exit(f"The address /{site['path']}/ is already used by another site")
        shutil.copytree(src, dest, dirs_exist_ok=True)
        print(f"{site['folder']} -> /{site['path']}")


if __name__ == "__main__":
    assemble(ROOT / "_site")
