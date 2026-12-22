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

# (category id, label, strong keywords, ordinary keywords).
# In a headline a strong word counts 5 and an ordinary one 3. In the snippet every word counts 1.
RULES = [
    ("models", "Models & launches", r"""
        (?:new|open[- ]weights?|voice|speech|embedding|reasoning|foundation|frontier|language) (?:\w+ ){0,2}?models?|
        (?:releases?|launch(?:es)?|unveils?|debuts?|introduc(?:es|ing)|announces|rolls out|ships) (?:[\w.'’-]+ ){0,6}?(?:models?|opus|sonnet|gpt[-\w.]+)|
        \d+[- ]?(?:b|billion)[- ]parameters?|foundation models?|text-to-speech|speech-to-text|transcription|nano banana""", r"""
        gpt[- ]?\w*\d[\w.]*|gpt-ada|gemini \w*\s?\d|claude \w+ \d[\d.]*|opus|sonnet|haiku|llama|qwen\d*|mistral|deepseek|
        grok|llms?|ai models?|multimodal|parameters?|granite|lyria|lfm\d*|releases?|introducing|unveils?|debuts?"""),
    ("research", "Research", r"""
        researchers?|scientists?|physicists?|biologists?|mathematic\w+|study finds|neural networks?|theorem|proof|
        reinforcement learning|distillation|molecul\w+|biology|report forecast""", r"""
        research|stud(?:y|ies)|papers?|arxiv|benchmarks?|evaluation|breakthrough|datasets?|faster|training|explained|
        charts|microbial|quantum|recall|specializer"""),
    ("business", "Business & funding", r"""
        raises? \$?[\d.]+\w*|seed funding|series [a-f]|valuation|acquires?|acquisition|ipo|invests? \$?\d*|funding round|vc fund|
        startups? (?:raises|\w+ raises)|\$[\d.,]+ ?(?:m|b|mn|bn|million|billion)?\+? deals?|nine-figure deals?|on sale|
        (?:₹|rs\.? ?)[\d.,]+ ?(?:cr|crore|lakh)|partners with|teams up with|ad market|launches with \$[\d.]+\w*""", r"""
        raises?|raised|funding|invest(?:s|ing|ment|or|ors)?|backs|revenue|profits?|stake|deals?|startups?|partners?|partnership|
        ceo|hir(?:ed|ing)|market|advertis\w+|enterprises?|companies|business|taps|service|fire|finance"""),
    ("policy", "Policy & safety", r"""
        regulat\w+|laws?|lawmakers?|lawsuit|sues?|sued|courts?|senate|congress|parliament|ftc|settles|compels|requires|
        export controls?|guardrails?|whistleblower|deepfakes?|safeguards?|cyber ?attack\w*|cyberattackers?|cybersecurity|
        smuggling|kill switch|safety|mandatory|speed limit|dangerous ai|dangers?|scams?|malware|malicious|superpowers|ai weapons|
        (?:quits|leaves) (?:\w+ ){0,3}?over|restrict(?:ing|ions?)|suspends|rogue|self-improvement|define limits|kill|mental health""", r"""
        policy|governments?|bans?|banned|copyright|privacy|whistle\w*|ethic\w*|cyber\w*|security|oversight|concerns?|
        warns?|warning|warnings|disclose|label|rules?|risks?|fear|eff|nobel|race|exposures?|trail|blocking|lapse|deleted|leav(?:es|ing)"""),
    ("tools", "Tools & apps", r"""
        ai coding|vibe coding|coding agents?|programming language|slop code|apps?|browser|extension|dictation|voice and video|
        chatgpt|siri|workspace|iphone|control of your computer|translation|agentic operating system|framework\w*|
        shopping|film\w*|open[- ]source ai tools?|exams""", r"""
        agents?|agentic|assistant|codex|copilot|cursor|claude code|coding|code|plugin|feature|sdk|api|developers?|
        open[- ]source|vllm|workflows?|translat\w+|search|chatbots?|platform|software|tools?|users|muse|portal"""),
    ("chips", "Chips & hardware", r"""
        chips?|chipmakers?|gpus?|tpus?|semiconductors?|data ?cent(?:er|re)s?|supercomputer|smart speaker|hardware|
        cooling systems?|efa\w*|compiler|cut off from nvidia|taking on nvidia""", r"""
        nvidia|amd|tsmc|intel|etched|foxconn|cooling|power grid|inference|accelerat(?:ed|or)s?|jetson|huawei|device|compute|electricity"""),
    ("robotics", "Robotics", r"""
        robots?|robotics?|humanoids?|drones?|self-driving|autonomous (?:vehicles?|cars?|driving)|robotaxis?|embodied(?: ai)?""", r"""
        waymo|isaac|physical ai|factory floors?"""),
]
INDIA = r"""
    india|indian|indians|indiaai|bharat|bengaluru|bangalore|mumbai|delhi|hyderabad|chennai|pune|kolkata|noida|gurugram|
    maharashtra|karnataka|tamil nadu|kerala|gujarat|telangana|iits?|meity|nasscom|cert-in|rbi|sebi|upi|aadhaar|bfsi|
    sarvam|krutrim|reliance (?:industries|jio|intelligence)|ambani|jio|airtel|tcs|infosys|wipro|hcltech|hcl|tech mahindra|
    ltimindtree|coforge|persistent systems|upgrad|e2e networks|meesho|flipkart|zomato|swiggy|paytm|phonepe|zoho|razorpay|
    triton investment|gccs?|(?:₹|rs\.?) ?[\d.,]+|crore|lakh"""
# The order here is the order of the tabs on the site.
LABELS = {"india": "India", "layoffs": "Layoffs"} | {cid: label for cid, label, *_ in RULES} | {"other": "Other"}


def _compile(pattern):
    # Collapse the layout whitespace, keep single spaces inside phrases.
    body = "|".join(p.strip() for p in re.sub(r"\s*\n\s*", "", pattern.strip()).split("|"))
    return re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.I)


MATCHERS = {cid: (_compile(strong), _compile(normal)) for cid, _, strong, normal in RULES}
INDIA_RX = _compile(INDIA)
AI_TERMS = _compile(r"""
    ai|a\.i\.|artificial intelligence|machine learning|deep learning|llms?|gpt[-\w.]*|chatgpt|openai|anthropic|
    claude|gemini|deepmind|copilot|chatbots?|agentic|ai agents?|generative|neural networks?|robots?|robotics|
    gpus?|language models?|hugging face|mistral|deepseek|perplexity|nvidia|foundation models?|transformers?""")
LAYOFFS = _compile(r"""
    lay(?:s|ing)?[ -]?offs?|laid[ -]off|job (?:cuts?|losses)|workforce reductions?|retrench\w*|downsiz\w+|
    (?:cuts?|cutting|slash(?:es|ing)?|axes|sheds?) (?:\w+ ){0,3}?(?:[\d,.]+ ?%|jobs|staff|roles|workers|employees|workforce)""")
PAID = re.compile(r"brought to you by|sponsored (?:by|content|post)|partner content|paid (?:post|partnership)|advertorial", re.I)
# Specific subjects win ties against broad ones.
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
    hits = lambda rx, where: len({m.lower() for m in rx.findall(where)})
    # An Indian newsroom need only mention India once in the snippet. Others must name it in the headline or twice.
    india = INDIA_RX.search(title) or hits(INDIA_RX, text) >= (1 if hint == "india" else 2)
    main = force
    if not main:
        scores = {cid: 5 * hits(strong, title) + 3 * hits(normal, title) + hits(strong, text) + hits(normal, text)
                  for cid, (strong, normal) in MATCHERS.items()}
        if hint in scores:
            scores[hint] += 2
        main = max(PRIORITY, key=lambda c: (scores[c], -PRIORITY.index(c)))
        if scores[main] < 3:  # one stray word in a snippet is not enough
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


ARTICLE_KEYS = ("title", "url", "source", "time", "snippet", "cats")

COMPANIES = _compile(r"""
    openai|anthropic|google|deepmind|microsoft|meta|amazon|aws|apple|nvidia|amd|intel|tsmc|huawei|mistral|deepseek|qwen|alibaba|
    kimi|moonshot|xai|perplexity|oracle|ibm|salesforce|adobe|spotify|netflix|canva|tesla|samsung|qualcomm|tcs|infosys|wipro|
    hcltech|cognizant|accenture|deloitte|reliance|jio|airtel|flipkart|zomato|paytm|meesho|sarvam|databricks|snowflake|
    inworld|cursor|hugging face|liquid ai|stability|cohere|runway|elevenlabs|uber|waymo|vodafone|automattic|flock|vanta""")
# Headlines that say opposite things, or describe different steps of a story, are separate news.
OPPOSITES = [(_compile(x), _compile(y)) for x, y in [
    (r"dismiss\w*|reject\w*|den(?:y|ies|ied)|blocks?|blocked|halts?|refus\w+", r"allows?|allowed|approv\w+|grants?|granted|accepts?|clears?|cleared"),
    (r"delays?|delayed|postpon\w+|pauses?|paused|pushed back|suspends?|suspended|scraps?|shut(?:s|ting)? down", r"enforc\w+|launch(?:es|ed)?|releases?|released|starts?|begins?|passes|resumes?|unveils?"),
    (r"bans?|banned|restrict\w*", r"unbans?|lifts?|lifted|loosen\w*|eases?|legali[sz]es"),
    (r"wins?|won|beats?", r"loses?|lost|defeat(?:s|ed)?"),
    (r"raises?|rises?|jumps?|surges?|grows?|gains?|hikes?", r"cuts?|falls?|drops?|slumps?|shrinks?|slashes|plunges?"),
    (r"hires?|hiring|recruits?|adds jobs", r"lay(?:s|ing)? ?offs?|laid off|fires?|fired|cuts jobs"),
    (r"sues?|sued|lawsuit", r"settles?|settled|settlement|drops? (?:the )?(?:case|suit|lawsuit)"),
    (r"confirms?|admits?", r"denies|denied"),
    (r"acquires?|buys?|merges?", r"abandons?|walks away|calls off|sells?"),
]]
NEGATION = _compile(r"no|not|never|won['’]t|didn['’]t|doesn['’]t|isn['’]t|can['’]t|without|false|fake")


def conflict(a, b):
    """True when two headlines cannot be the same event, however many words they share."""
    names = lambda t: {m.lower() for m in COMPANIES.findall(t)}
    figures = lambda t: set(re.findall(r"(?<![\w.,])\d+(?:[.,]\d+)*(?=(?:[mbk]n?|cr|%)?(?!\w))", t, re.I))
    na, nb, fa, fb = names(a), names(b), figures(a), figures(b)
    if na - nb and nb - na or fa and fb and not fa & fb:
        return True
    if bool(NEGATION.search(a)) != bool(NEGATION.search(b)):
        return True
    return any((x.search(a) and y.search(b) and not y.search(a) and not x.search(b)) or
               (y.search(a) and x.search(b) and not x.search(a) and not y.search(b)) for x, y in OPPOSITES)


def group_stories(stories, official=()):
    """Joins reports of one event from different publishers into one story.

    Rare shared words (a product name, a person) count for more than common ones. Groups are worked out
    afresh on every run, so a bad match does not stick. No article is ever dropped.
    """
    arts = list({a["url"]: {k: a.get(k, "") for k in ARTICLE_KEYS} | {"cats": a.get("cats") or s["cats"]}
                 for s in reversed(stories) for a in [*reversed(s.get("also", [])), s]}.values())
    arts.sort(key=lambda a: (a["time"], a["url"]))
    heads = [words(a["title"]) for a in arts]
    bodies = [words(a["title"] + " " + a["snippet"]) for a in arts]
    freq = Counter(w for body in bodies for w in body)
    weight = {w: math.log(1 + max(len(arts), 50) / f) for w, f in freq.items()}
    total = lambda ws: sum(weight[w] for w in ws)
    head_sum, body_sum = [total(h) or 1 for h in heads], [total(b) or 1 for b in bodies]

    def score(i, j):
        value = total(heads[i] & heads[j]) / min(head_sum[i], head_sum[j])
        return value + total(bodies[i] & bodies[j]) / math.sqrt(body_sum[i] * body_sum[j])

    pairs = []
    for i in range(len(arts)):
        for j in range(i):
            shared = len(heads[i] & heads[j])
            if shared < 2 or arts[i]["source"] == arts[j]["source"] or arts[i]["time"] - arts[j]["time"] > 2.5 * 86400:
                continue
            value = score(i, j)
            if value >= (0.57 if shared >= 3 else 0.93) and not conflict(arts[i]["title"], arts[j]["title"]):
                pairs.append((value, i, j))
    groups = {i: [i] for i in range(len(arts))}
    home = list(range(len(arts)))
    for _, i, j in sorted(pairs, reverse=True):  # surest matches first
        g, h = home[i], home[j]
        if g == h or {arts[x]["source"] for x in groups[g]} & {arts[x]["source"] for x in groups[h]}:
            continue
        cross = [(x, y) for x in groups[g] for y in groups[h]]
        # The two groups must agree as a whole, so A-B, B-C, C-D cannot chain unrelated stories together.
        if any(conflict(arts[x]["title"], arts[y]["title"]) for x, y in cross) or sum(score(x, y) for x, y in cross) / len(cross) < 0.42:
            continue
        for x in groups.pop(h):
            home[x] = g
            groups[g].append(x)

    out = []
    for members in groups.values():
        # Lead with a newsroom's report when there is one, then the earliest.
        members = sorted((arts[x] for x in members), key=lambda a: (a["source"] in official, a["time"]))
        main, cats = members[0], members[0]["cats"]
        extra = [t for t in ("india", "layoffs") if any(t in a["cats"] for a in members) and t != cats[0]]
        out.append({"id": hashlib.sha1(main["url"].encode()).hexdigest()[:12], **main,
                    "cats": cats[:1] + extra, "also": members[1:]})
    return sorted(out, key=lambda s: -s["time"])


def day_of(stamp):
    return time.strftime("%Y-%m-%d", time.gmtime(stamp + IST))


def pick_daily(stories, old, now, official=()):
    """One story of the day: the one most newsrooms cover, then the newest. Picks are kept for a week.

    Company blogs do not count as coverage. Until two newsrooms report the same story, the day has
    no pick of its own and the site keeps showing the last one.
    """
    urls = lambda s: {s["url"], *(a["url"] for a in s["also"])}
    size = lambda s: sum(a["source"] not in official for a in [s, *s["also"]])
    entry = lambda day, s: {"day": day, **{k: s[k] for k in (*ARTICLE_KEYS, "also")}, "newsrooms": size(s)}
    today, picks = day_of(now), {}
    for pick in old:  # refresh, so later reports and publisher corrections show up
        match = max((s for s in stories if urls(s) & urls(pick)), key=size, default=None)
        fresh = entry(pick["day"], match or pick)
        if fresh["newsrooms"] >= 2 and not any(urls(p) & urls(fresh) for p in picks.values()):
            picks[pick["day"]] = fresh

    def best(pool, day):
        used = set().union(*(urls(p) for d, p in picks.items() if d != day))
        pool = [s for s in pool if s["cats"][0] not in ("other", "layoffs") and size(s) >= 2 and not urls(s) & used]
        return max(pool, key=lambda s: (size(s), s["time"]), default=None)

    for back in range(6, 0, -1):  # fill days that have no pick yet
        day = day_of(now - back * 86400)
        found = best([s for s in stories if day_of(s["time"]) == day], day) if day not in picks else None
        if found:
            picks[day] = entry(day, found)
    found = best([s for s in stories if now - s["time"] < 36 * 3600], today)
    # Once chosen, today's pick changes only when another story is clearly bigger.
    if found and (today not in picks or size(found) >= picks[today]["newsrooms"] + 2):
        picks[today] = entry(today, found)
    return [picks[d] for d in sorted(picks, reverse=True)][:7]


def parse_feed(feed, raw, now):
    parsed = feedparser.parse(raw)
    if not parsed.entries:
        raise ValueError("no stories in feed")
    stories = []
    for entry in parsed.entries:
        try:
            title, url = clean_text(entry.get("title")), clean_url(entry.get("link"))
        except ValueError:  # one malformed link must not lose the whole feed
            continue
        if not title or not url or PAID.search(title + " " + clean_text(entry.get("summary"))):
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
        cats = categorise(title, snippet(entry.get("summary")), feed.get("hint"), feed.get("force")) if about_ai else []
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
    give_up, parts, size = time.monotonic() + 40, [], 0
    with urllib.request.urlopen(req, timeout=20) as res:
        while chunk := res.read1(65536):
            parts.append(chunk)
            size += len(chunk)
            if size > 12_000_000 or time.monotonic() > give_up:
                raise TimeoutError("feed too large or too slow")
    return b"".join(parts)


def merge_fresh(old, fresh):
    """Publisher corrections win: a re-read article replaces the stored title, snippet and category."""
    new = {a["url"]: a for a in fresh}
    known, out = set(), []
    for story in old:
        for art in [story, *story.get("also", [])]:
            known.add(art["url"])
            late = new.get(art["url"], {})
            keep = {k: late.get(k) or art.get(k) or story.get(k) for k in ("title", "snippet", "cats")}
            out.append({k: art.get(k) for k in ("url", "source", "time")} | keep | {"also": []})
    return out + [a for a in fresh if a["url"] not in known]


def limit_companies(stories, companies, most=6):
    """Company blogs would swamp the news, so only the newest few that no newsroom covered are kept."""
    seen, out = Counter(), []
    for s in stories:  # newest first
        if s["source"] in companies:
            seen[s["source"]] += 1
            if seen[s["source"]] > most:
                continue
        out.append(s)
    return out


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
    companies = {f["name"] for f in feeds if f.get("official") == "company"}
    names = {f.get("source", f["name"]) for f in feeds}
    articles = [a for a in merge_fresh(old, fresh) if keep(a) and a["source"] in names]
    stories = limit_companies(group_stories(articles, official), companies)[:MAX_STORIES]
    status = [{"name": f["name"], "ok": err is None, "error": err} for f, _, err in results]
    return stories, status


def save(path, stories, status, now, daily=(), readers=None, companies=()):
    head = {"updated": now, "companies": sorted(companies), "daily": list(daily), "readers": readers or {}, "categories": LABELS, "sources": status}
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
    save(OUT, stories, status, now, pick_daily(stories, old.get("daily", []), now, official),
         pick_for_readers(stories, official, now), {f["name"] for f in feeds if f.get("official") == "company"})
    print(f"{len(stories)} stories from {sum(s['ok'] for s in status)}/{len(status)} sources")


if __name__ == "__main__":
    main()
