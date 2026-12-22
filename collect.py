"""Collects AI news from RSS feeds, sorts it into categories, writes site/data/news.json.

Run:  python collect.py
Feeds live in feeds.json. Categories and their keywords are in RULES below.
"""
import calendar
import hashlib
import html
import json
import math
import re
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser

from readers import pick_for_readers

ROOT = Path(__file__).parent
OUT = ROOT / "site" / "data" / "news.json"
KEEP_DAYS = 14
KEEP_LAYOFF_DAYS = 60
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
LABELS = {"layoffs": "Layoffs"} | {cid: label for cid, label, _ in RULES} | {"other": "Other"}


def _compile(pattern):
    # Collapse the layout whitespace, keep single spaces inside phrases.
    body = "|".join(p.strip() for p in re.sub(r"\s*\n\s*", "", pattern.strip()).split("|"))
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.I)


MATCHERS = {cid: _compile(p) for cid, _, p in RULES}
AI_TERMS = _compile(r"""
    ai|a\.i\.|artificial intelligence|machine learning|deep learning|llms?|gpt[-\w.]*|chatgpt|openai|anthropic|
    claude|gemini|deepmind|copilot|chatbots?|agentic|ai agents?|generative|neural networks?|robots?|robotics|
    gpus?|language models?|hugging face|mistral|deepseek|perplexity|nvidia|foundation models?|transformers?""")
LAYOFFS = re.compile(r"""(?<!\w)(?:lay(?:s|ing)?[ -]?offs?|laid[ -]off|job (?:cuts?|losses)|
    (?:cuts?|cutting|slash(?:es|ing)?|axes|sheds?) (?:\w+ ){0,3}?(?:[\d,.]+ ?%|jobs|staff|roles|workers|employees|workforce)|
    workforce reductions?|retrench\w*|downsiz\w+)(?!\w)""".replace("\n    ", ""), re.I)
# Specific subjects win ties over broad ones.
PRIORITY = ["robotics", "policy", "chips", "business", "research", "models", "tools"]

STOP = set("""a an the of to in on for and or with by at from is are be its it as how why what new says after over
    into ai can now has have will this that their your you we our more than but not up out about amid""".split())
IST = 19800  # India time, seconds ahead of UTC: the story of the day changes at midnight in India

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


def words(text):
    """Meaningful words of a headline, with simple endings and British spellings evened out."""
    out = set()
    for w in re.findall(r"\d+(?:\.\d+)+|\w+", re.sub(r"['’]s\b", "", text.lower())):
        if w not in STOP:
            w = re.sub(r"is(e|ed|es|ing)$", r"iz\1", w) if len(w) > 6 else w
            out.add(re.sub(r"(ing|ed|es|s|e)$", "", w) if len(w) > 4 else w)
    return out


ARTICLE_KEYS = ("title", "url", "source", "time", "snippet")


def group_stories(stories, official=()):
    """Joins reports of one event from different publishers into one story.

    Rare shared words (a product name, a person) count for more than common ones.
    Groups found on an earlier run stay together.
    """
    arts, group_of, by_url = [], [], {}
    for n, story in enumerate(stories):
        for art in [story, *story.get("also", [])]:
            if art["url"] in by_url:
                continue
            by_url[art["url"]] = len(arts)
            arts.append({k: art.get(k, "") for k in ARTICLE_KEYS} | {"cats": story["cats"]})
            group_of.append(n)
    heads = [words(a["title"]) for a in arts]
    bodies = [words(a["title"] + " " + a["snippet"]) for a in arts]
    freq = Counter(w for body in bodies for w in body)
    weight = {w: math.log(1 + max(len(arts), 50) / f) for w, f in freq.items()}
    total = lambda ws: sum(weight[w] for w in ws)

    def same(i, j):
        shared = heads[i] & heads[j]
        if len(shared) < 2 or abs(arts[i]["time"] - arts[j]["time"]) > 2.5 * 86400:
            return False
        score = total(shared) / min(total(heads[i]), total(heads[j]))
        score += total(bodies[i] & bodies[j]) / math.sqrt(total(bodies[i]) * total(bodies[j]))
        return score >= (0.57 if len(shared) >= 3 else 0.93)

    for i in range(len(arts)):
        for j in range(i):
            if group_of[i] != group_of[j] and arts[i]["source"] != arts[j]["source"] and same(i, j):
                old, new = group_of[i], group_of[j]
                group_of = [new if g == old else g for g in group_of]

    groups = {}
    for art, g in zip(arts, group_of):
        groups.setdefault(g, []).append(art)
    out = []
    for members in groups.values():
        extra = [tag for tag in ("india", "layoffs") if any(tag in a["cats"] for a in members)]
        # Lead with a newsroom's report when there is one, then the earliest.
        members.sort(key=lambda a: (a["source"] in official, a["time"]))
        main, also, seen = members[0], [], {members[0]["source"]}
        for art in members[1:]:
            if art["source"] not in seen:
                seen.add(art["source"])
                also.append({k: art[k] for k in ARTICLE_KEYS})
        out.append({"id": hashlib.sha1(main["url"].encode()).hexdigest()[:12], **main, "also": also,
                    "cats": main["cats"][:1] + [tag for tag in extra if tag != main["cats"][0]]})
    return sorted(out, key=lambda s: -s["time"])


def day_of(stamp):
    return time.strftime("%Y-%m-%d", time.gmtime(stamp + IST))


def pick_daily(stories, old, now):
    """One story of the day: the one most publishers cover, then the newest. Earlier picks are kept for a week."""
    urls = lambda s: {s["url"], *(a["url"] for a in s["also"])}
    size = lambda s: 1 + len(s["also"])
    entry = lambda day, s: {"day": day, **{k: s[k] for k in (*ARTICLE_KEYS, "cats", "also")}}
    today, picks = day_of(now), {p["day"]: p for p in old}
    # Refresh old picks, so publishers who report later are counted too.
    for day, pick in list(picks.items()):
        match = next((s for s in stories if urls(s) & urls(pick)), None)
        if match and size(match) >= size(pick):
            picks[day] = entry(day, match)

    def best(pool, day):
        used = set().union(*(urls(p) for d, p in picks.items() if d != day))
        pool = [s for s in pool if s["source"] != "arXiv" and s["cats"][0] not in ("other", "layoffs") and not urls(s) & used]
        return max(pool, key=lambda s: (size(s), s["time"]), default=None)

    for back in range(6, 0, -1):  # fill days that have no pick yet, if a story clearly led that day
        day = day_of(now - back * 86400)
        found = best([s for s in stories if day_of(s["time"]) == day], day) if day not in picks else None
        if found and size(found) >= 2:
            picks[day] = entry(day, found)
    found = best([s for s in stories if now - s["time"] < 36 * 3600], today)
    # Once chosen, today's pick changes only when another story is clearly bigger.
    if found and (today not in picks or size(found) >= size(picks[today]) + 2):
        picks[today] = entry(today, found)
    return [picks[d] for d in sorted(picks, reverse=True)][:7]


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
        layoffs = bool(feed.get("layoffs") or LAYOFFS.search(title))
        about_ai = feed.get("ai_only") or is_ai(title, text)
        if not about_ai and not layoffs:
            continue
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        when = min(calendar.timegm(stamp), now) if stamp else now
        if when < now - (KEEP_LAYOFF_DAYS if layoffs else KEEP_DAYS) * 86400:
            continue
        # Layoffs that have nothing to do with AI appear only in the Layoffs tab.
        cats = categorise(title, text[:600], feed.get("hint"), feed.get("force")) if about_ai else []
        cats += ["layoffs"] * layoffs
        stories.append({
            "id": hashlib.sha1(url.encode()).hexdigest()[:12], "title": title, "url": url,
            "source": feed.get("source", feed["name"]), "time": int(when), "snippet": snippet(entry.get("summary")),
            "cats": cats, "also": [],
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
    keep = lambda s: now - s["time"] <= (KEEP_LAYOFF_DAYS if "layoffs" in s["cats"] else KEEP_DAYS) * 86400
    # Old stories go first so an already published story keeps its place and date.
    official = {f["name"] for f in feeds if f.get("official")}
    stories = group_stories([s for s in old if keep(s)] + fresh, official)[:MAX_STORIES]
    status = [{"name": f["name"], "ok": err is None, "error": err} for f, _, err in results]
    return stories, status


def save(path, stories, status, now, daily=(), readers=None):
    head = {"updated": now, "daily": list(daily), "readers": readers or {}, "categories": LABELS, "sources": status}
    # One story per line keeps the hourly commits tiny.
    lines = ",\n".join(json.dumps(s, ensure_ascii=False) for s in stories)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(head, ensure_ascii=False)[:-1] + ',\n"stories": [\n' + lines + "\n]}\n", encoding="utf-8")


def main():
    feeds = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    now = int(time.time())
    stories, status = collect(feeds, old.get("stories", []), now)
    for s in status:
        print("ok    " if s["ok"] else "FAILED", s["name"], s["error"] or "")
    if not any(s["ok"] for s in status):
        sys.exit("Every feed failed, so the existing news was left as it is.")
    official = {f["name"] for f in feeds if f.get("official")}
    save(OUT, stories, status, now, pick_daily(stories, old.get("daily", []), now), pick_for_readers(stories, official, now))
    print(f"{len(stories)} stories from {sum(s['ok'] for s in status)}/{len(status)} sources")


if __name__ == "__main__":
    main()
