"""Writes the HTML file for every page of the site. Run it after changing anything here, in site/app.css or in site/app.js:

    python pages.py

The look is in site/app.css and the behaviour in site/app.js. News is loaded from site/data/news.json.
"""
import hashlib
import html
from pathlib import Path

from collect import LABELS

SITE = Path(__file__).parent / "site"
# Your GoatCounter code: the first part of https://CODE.goatcounter.com. Empty means visits are not counted.
COUNTER = "tejendra"
# The front page of all the Khabar sites
HUB = "https://ironman8318.github.io/khabar-hub/"
TOPICS = {
    "models": "New AI models and what they can do.",
    "research": "What scientists and labs are finding out.",
    "business": "Funding, deals and company moves.",
    "policy": "Laws, lawsuits, security and safety.",
    "tools": "Apps and tools you can use.",
    "chips": "Chips, data centres and devices.",
    "robotics": "Robots, drones and self-driving.",
    "other": "Everything that fits nowhere else.",
}
# (folder, view, category, heading, one line under it)
PAGES = [
    ("", "home", "", "AI Khabar", "AI news from many sources, sorted and updated through the day."),
    ("today", "today", "", "Today in 5", "Five AI stories in plain English. Swipe through them in two minutes."),
    ("latest", "list", "all", "Latest", "Every story, newest first."),
    ("for-you", "foryou", "", "For you", "Five stories that matter to you, and what to do about them."),
    ("india", "list", "india", "India", "AI news from India and about India."),
    ("layoffs", "layoffs", "layoffs", "Layoffs", "How many jobs have gone, and the latest cuts."),
    ("topics", "topics", "", "Topics", "Pick a subject."),
    ("story-of-the-day", "story", "", "Story of the day", "The story most news sites are covering."),
    ("search", "search", "all", "Search", "Find a story by word or source."),
] + [(f"topics/{cid}", "list", cid, LABELS[cid], line) for cid, line in TOPICS.items()]

ICONS = {
    "home": '<path d="M3 11l9-8 9 8v10h-6v-6H9v6H3z"/>',
    "latest": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "for-you": '<circle cx="12" cy="8" r="4.2"/><path d="M4 21c.6-4.6 4-7 8-7s7.4 2.4 8 7"/>',
    "india": '<path d="M5 22V3M5 4h14l-3 4.5 3 4.5H5"/>',
    "topics": '<path d="M4 4h6.5v6.5H4zM13.5 4H20v6.5h-6.5zM4 13.5h6.5V20H4zM13.5 13.5H20V20h-6.5z"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
}
MENU = [("", "Home"), ("today", "Today in 5"), ("latest", "Latest"), ("for-you", "For you"), ("india", "India"), ("layoffs", "Layoffs"), ("topics", "Topics")]


def asset(name):
    """Adds a short fingerprint, so browsers fetch the new file whenever it changes."""
    return f"{name}?v={hashlib.sha1((SITE / name).read_bytes()).hexdigest()[:8]}"


def icon(name):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def page(folder, view, cat, heading, line):
    root = "../" * len([p for p in folder.split("/") if p]) or "./"
    section = folder.split("/")[0]
    here = lambda f: ' aria-current="page"' if f == section else ""
    top = "".join(f'<a href="{root}{f + "/" if f else ""}"{here(f)}>{name}</a>' for f, name in MENU)
    # Today in 5 and Layoffs are one tap away on the home page, which keeps the phone bar to five items.
    bar = "".join(f'<a href="{root}{f + "/" if f else ""}"{here(f)}>{icon(f or "home")}{name}</a>' for f, name in MENU if f not in ("layoffs", "today"))
    title = "AI Khabar" if view == "home" else f"{heading} | AI Khabar"
    head = "" if view == "home" else '<h1 class="hide">Today in 5</h1>\n' if view == "today" else f'<div class="head"><div class="in"><h1>{html.escape(heading)}</h1><p>{html.escape(line)}</p></div></div>\n'
    counter = f'\n<script data-goatcounter="https://{COUNTER}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>' if COUNTER else ""
    privacy = "<p>Visits are counted without cookies, using GoatCounter.</p>" if COUNTER else ""
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(line)}">
<meta name="theme-color" content="#a9c7ff">
<link rel="icon" href="{root}icon.svg">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anek+Latin:wght@700&family=Baloo+2:wght@800&family=Mukta:wght@400;700&display=swap">
<link rel="stylesheet" href="{root}{asset("app.css")}">
<script src="{root}{asset("app.js")}" defer></script>{counter}
</head>
<body data-view="{view}" data-cat="{cat}" data-root="{root}">
<header class="top"><div class="in"><a class="logo" href="{root}">AI Khabar</a><nav class="menu" aria-label="Main">{top}</nav><a class="hub" href="{HUB}">All sites</a><a class="find" href="{root}search/" aria-label="Search">{icon("search")}</a></div></header>
<p class="late" id="late" role="status" hidden></p>
{head}<main id="main" class="in"><p class="wait">Loading the latest AI news</p></main>
<footer><div class="in"><p id="updated"></p><p>AI Khabar links to the original publishers, who own their headlines and articles. Stories are sorted automatically, so a few will be in the wrong place.</p><p><a href="https://github.com/ironman8318/ai-khabar/issues/new">Report a mistake or ask for a removal</a></p>{privacy}</div></footer>
<nav class="bar" aria-label="Main">{bar}</nav>
</body>
</html>
'''


def build(site=SITE):
    for spec in PAGES:
        path = site / spec[0] / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page(*spec), encoding="utf-8")


if __name__ == "__main__":
    build()
    print(f"{len(PAGES)} pages written")
