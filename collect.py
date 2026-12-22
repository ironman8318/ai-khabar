"""Collects AI news from RSS feeds, sorts it into categories, writes site/data/news.json.

Run:  python collect.py
Feeds live in feeds.json. Categories and their keywords are in RULES below.
"""
import calendar
import hashlib
import html
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser

ROOT = Path(__file__).parent
OUT = ROOT / "site" / "data" / "news.json"
KEEP_DAYS = 14
MAX_STORIES = 1500
SNIPPET_CHARS = 180
USER_AGENT = "AIKhabarBot/1.0 (RSS news reader)"

# (category id, label, keywords). A headline match counts 3, a snippet match 1.
RULES = [
    ("models", "Models & launches", r"""
        releases?|launch(?:es|ed)?|introducing|introduces|unveils?|debuts?|new (?:ai )?models?|
        open[- ]weights?|gpt[- ]?\w*\d[\w.]*|gpt-ada|gemini \w*\s?\d|claude|opus|sonnet|haiku|llama|qwen\d*|
        mistral|deepseek|grok|foundation models?|llms?|multimodal|parameters?|granite|lyria|lfm\d*|tokens?"""),
    ("research", "Research", r"""
        research(?:ers?)?|scientists?|physicists?|biologists?|stud(?:y|ies)|papers?|arxiv|benchmarks?|
        evaluation|breakthrough|distillation|reinforcement learning|neural networks?|theorem|dataset"""),
    ("business", "Business & funding", r"""
        raises?|raised|funding|series [a-f]|valuation|valued|acquires?|acquisition|merger|ipo|invests?|
        investment|invest|backs|revenue|profits?|stake|deals?|startups?|partners?|partnership|ceo|layoffs?|
        hir(?:ed|ing)|market|advertis\w+|\$[\d.]+ ?(?:m|b|million|billion)\b|(?:₹|rs\.?) ?[\d.,]+ ?(?:cr|crore|lakh)"""),
    ("policy", "Policy & safety", r"""
        regulat\w+|laws?|lawmakers?|lawsuit|sues?|sued|courts?|senate|congress|parliament|governments?|eu ai act|
        ban(?:s|ned)?|export controls?|copyright|safety|guardrails?|privacy|deepfakes?|whistleblower|ethic\w*|
        cybersecurity|cyber|security|smuggling|oversight|restrict\w*|concerns?|misinformation|eff"""),
    ("tools", "Tools & apps", r"""
        apps?|agents?|agentic|assistant|chatgpt|codex|copilot|cursor|claude code|coding|plugin|extension|
        browser|feature|sdk|api|developers?|open[- ]source|vllm|workflow|dictation|translat\w+|search|
        chatbots?|vibe coding|platform|code|software"""),
    ("chips", "Chips & hardware", r"""
        chips?|chipmakers?|gpus?|tpus?|semiconductors?|nvidia|amd|tsmc|intel|etched|foxconn|data ?cent(?:er|re)s?|
        cooling|power grid|inference|accelerat(?:ed|or)s?|jetson|supercomputer|smart speaker"""),
    ("robotics", "Robotics", r"""
        robots?|robotics?|humanoids?|drones?|self-driving|autonomous (?:vehicles?|cars?|driving)|robotaxis?|
        waymo|isaac|physical ai|embodied"""),
    ("india", "India", r"""
        india|indian|indiaai|bharat|bengaluru|bangalore|mumbai|delhi|hyderabad|chennai|pune|iits?|meity|
        sarvam|krutrim|reliance|jio|tcs|infosys|wipro|upgrad|coforge|gccs?|(?:₹|\brs\.?) ?\d"""),
]
LABELS = {cid: label for cid, label, _ in RULES} | {"other": "Other"}


def _compile(pattern):
    # Collapse the layout whitespace, keep single spaces inside phrases.
    body = "|".join(p.strip() for p in re.sub(r"\s*\n\s*", "", pattern.strip()).split("|"))
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.I)


MATCHERS = {cid: _compile(p) for cid, _, p in RULES}
AI_TERMS = _compile(r"""
    ai|a\.i\.|artificial intelligence|machine learning|deep learning|llms?|gpt[-\w.]*|chatgpt|openai|anthropic|
    claude|gemini|deepmind|copilot|chatbots?|agentic|ai agents?|generative|neural networks?|robots?|robotics|
    gpus?|language models?|hugging face|mistral|deepseek|perplexity|nvidia|foundation models?|transformers?""")
# Specific subjects win ties over broad ones.
PRIORITY = ["robotics", "policy", "chips", "business", "research", "models", "tools"]

STOP = set("a an the of to in on for and or with by at from is are be its it as how why what new says after over into".split())


def clean_text(raw):
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", raw or "", flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text).strip()


def snippet(raw):
    text = clean_text(raw)
    text = re.sub(r"^arXiv:\S+ Announce Type: \S+ (?:Abstract: )?", "", text)
    text = re.sub(r"\s*The post .{5,200} appeared first on .*$", "", text)
    if len(text) <= SNIPPET_CHARS:
        return text
    return text[:SNIPPET_CHARS].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"


def clean_url(url):
    """Only http(s) links survive; tracking parameters are dropped."""
    parts = urlsplit((url or "").strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    query = [(k, v) for k, v in parse_qsl(parts.query) if not re.match(r"utm_|fbclid|gclid|ref$", k)]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, urlencode(query), ""))


def is_ai(title, text):
    return bool(AI_TERMS.search(title) or len(AI_TERMS.findall(text)) >= 2)


def categorise(title, text, hint=None, force=None):
    """One main category, plus India as a second tag when it applies."""
    scores = {cid: 3 * len({m.lower() for m in rx.findall(title)}) + len({m.lower() for m in rx.findall(text)})
              for cid, rx in MATCHERS.items()}
    india = scores.pop("india") >= 3
    if force:
        main = force
    else:
        if hint in scores:
            scores[hint] += 2
        main = max(PRIORITY, key=lambda c: (scores[c], -PRIORITY.index(c)))
        if scores[main] == 0:
            main = "other"
    return [main, "india"] if india else [main]


def title_words(title):
    return {w for w in re.findall(r"\w+", title.lower()) if w not in STOP}


def same_story(a, b):
    """Two headlines about one story: mostly shared words, published within two days."""
    if abs(a["time"] - b["time"]) > 2 * 86400:
        return False
    wa, wb = title_words(a["title"]), title_words(b["title"])
    shared = len(wa & wb)
    return shared >= 4 and shared / len(wa | wb) >= 0.55


def merge_duplicates(stories):
    kept, seen_urls = [], set()
    for story in sorted(stories, key=lambda s: s["time"]):  # earliest report becomes the main link
        if story["url"] in seen_urls:
            continue
        seen_urls.add(story["url"])
        twin = next((k for k in reversed(kept) if story["source"] != k["source"] and same_story(k, story)), None)
        links = [{"source": story["source"], "url": story["url"]}] + story.get("also", [])
        if twin:
            have = {twin["source"]} | {x["source"] for x in twin["also"]}
            twin["also"] += [x for x in links if x["source"] not in have]
        else:
            kept.append({**story, "also": list(story.get("also", []))})
        seen_urls.update(x["url"] for x in links)
    return sorted(kept, key=lambda s: -s["time"])


def parse_feed(feed, raw, now):
    parsed = feedparser.parse(raw)
    if not parsed.entries:
        raise ValueError("no stories in feed")
    stories = []
    for entry in parsed.entries:
        title, url = clean_text(entry.get("title")), clean_url(entry.get("link"))
        if not title or not url:
            continue
        text = clean_text(entry.get("summary"))
        if not feed.get("ai_only") and not is_ai(title, text):
            continue
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        when = min(calendar.timegm(stamp), now) if stamp else now
        if when < now - KEEP_DAYS * 86400:
            continue
        stories.append({
            "id": hashlib.sha1(url.encode()).hexdigest()[:12], "title": title, "url": url,
            "source": feed["name"], "time": int(when), "snippet": snippet(entry.get("summary")),
            "cats": categorise(title, text[:600], feed.get("hint"), feed.get("force")), "also": [],
        })
    stories.sort(key=lambda s: -s["time"])
    return stories[: feed.get("max", 60)]


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, */*"})
    with urllib.request.urlopen(req, timeout=25) as res:
        return res.read(8_000_000)


def collect(feeds, old=(), now=None, get=download):
    now = now or int(time.time())

    def one(feed):
        try:
            return feed, parse_feed(feed, get(feed["url"]), now), None
        except Exception as err:  # one broken feed must never stop the others
            return feed, [], f"{type(err).__name__}: {err}"[:160]

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(one, feeds))
    fresh = [s for _, stories, _ in results for s in stories]
    cutoff = now - KEEP_DAYS * 86400
    # Old stories go first so an already published story keeps its place and date.
    stories = merge_duplicates([s for s in old if s["time"] >= cutoff] + fresh)[:MAX_STORIES]
    status = [{"name": f["name"], "ok": err is None, "error": err} for f, _, err in results]
    return stories, status


def save(path, stories, status, now, note=None):
    head = {"updated": now, "note": note, "categories": LABELS, "sources": status}
    # One story per line keeps the hourly commits tiny.
    lines = ",\n".join(json.dumps(s, ensure_ascii=False) for s in stories)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(head, ensure_ascii=False)[:-1] + ',\n"stories": [\n' + lines + "\n]}\n", encoding="utf-8")


def main():
    feeds = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))
    old = json.loads(OUT.read_text(encoding="utf-8"))["stories"] if OUT.exists() else []
    now = int(time.time())
    stories, status = collect(feeds, old, now)
    for s in status:
        print("ok    " if s["ok"] else "FAILED", s["name"], s["error"] or "")
    if not any(s["ok"] for s in status):
        sys.exit("Every feed failed, so the existing news was left as it is.")
    save(OUT, stories, status, now)
    print(f"{len(stories)} stories from {sum(s['ok'] for s in status)}/{len(status)} sources")


if __name__ == "__main__":
    main()
