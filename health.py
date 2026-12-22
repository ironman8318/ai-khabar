"""Fails the update run when too many sources are down, so GitHub emails the owner.

It runs last, after the site is already published, so readers still get the news that did arrive.
"""
import json
import sys
from pathlib import Path

status = json.loads((Path(__file__).parent / "site/data/news.json").read_text(encoding="utf-8"))["sources"]
down = [s for s in status if not s["ok"]]
for s in down:
    print("DOWN", s["name"], s["error"])
print(f"{len(status) - len(down)} of {len(status)} sources working")
if len(down) > 0.3 * len(status):
    sys.exit("More than 30% of the news sources failed.")
