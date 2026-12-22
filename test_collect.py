"""Run: python -m unittest"""
import json
import unittest

import collect as c

NOW = 1_800_000_000


def rss(*items):
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description></item>" for t, u, d in items)
    return f'<rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def story(title, source, t=NOW, url=None):
    return {"title": title, "source": source, "time": t, "url": url or f"https://{source}.com/{abs(hash(title))}",
            "snippet": "", "cats": ["models"], "also": []}


class Tests(unittest.TestCase):
    def test_categories(self):
        for title, want in [
            ("Healthcare AI startup Ellipsis Health raises $70M for its Sage care manager", ["business"]),
            ("US Senate passes new chip export controls", ["policy"]),
            ("AI taught robots to think. Now they need to learn to move.", ["robotics"]),
            ("Meet PRATHAM, the Indian Army's Homegrown 10-Billion-Parameter LLM", ["models", "india"]),
            ("upGrad Backs Lymph Labs with ₹38 Cr to Build AI for Indian Doctors", ["business", "india"]),
        ]:
            self.assertEqual(c.categorise(title, ""), want, title)

    def test_words_do_not_match_inside_other_words(self):
        self.assertFalse(c.is_ai("Rain and mail delays in Spain", ""))
        self.assertTrue(c.is_ai("Why AI needs power", ""))

    def test_unsafe_links_dropped_and_tracking_removed(self):
        self.assertIsNone(c.clean_url("javascript:alert(1)"))
        self.assertEqual(c.clean_url("https://A.com/x?utm_source=rss&id=2#top"), "https://a.com/x?id=2")

    def test_snippet_is_short_plain_text(self):
        out = c.snippet("<p>Hello <b>world</b> &amp; all</p><script>bad()</script>" + "word " * 100)
        self.assertTrue(out.startswith("Hello world & all"))
        self.assertNotIn("bad()", out)
        self.assertLessEqual(len(out), c.SNIPPET_CHARS + 1)

    def test_same_story_grouped_and_newsroom_leads(self):
        out = c.group_stories([
            story("Mistral 5. Nano and Flash", "Lab", NOW - 900),
            story("Mistral announces Nano and Flash, the first two Mistral 5 models", "A", NOW - 60),
            story("Mistral AI Releases Mistral 5 Flash and Nano Open-Weight Models", "B"),
            story("OpenAI releases new speech models", "B"),
        ], official={"Lab"})
        self.assertEqual(len(out), 2)
        merged = next(s for s in out if "Mistral" in s["title"])
        self.assertEqual((merged["source"], {x["source"] for x in merged["also"]}), ("A", {"B", "Lab"}))
        self.assertEqual([len(s["also"]) for s in c.group_stories(out)], [len(s["also"]) for s in out])

    def test_different_events_stay_apart(self):
        for a, b in [
            ("Savitar raises $45M for its AI operating system", "Ellipsis Health raises $70M for its Sage care manager"),
            ("OpenAI is loosening restrictions on its models for cybersecurity pros", "Microsoft CEO blasts AI labs for creating a cybersecurity crisis"),
        ]:
            self.assertEqual(len(c.group_stories([story(a, "A"), story(b, "B")])), 2, a)

    def test_opposite_or_different_events_never_merge(self):
        for a, b in [
            ("Judge dismisses Musk lawsuit against OpenAI", "Judge allows Musk lawsuit against OpenAI"),
            ("TCS partners with OpenAI on data centre", "Infosys partners with OpenAI on data centre"),
            ("EU delays AI Act rules for startups", "EU enforces AI Act rules for startups"),
            ("Sarvam raises $40M to build Indian language models", "Sarvam raises $90M to build Indian language models"),
            ("OpenAI will launch its phone in 2027", "OpenAI will not launch its phone in 2027"),
            ("New York Times sues OpenAI over copyright", "New York Times settles with OpenAI over copyright"),
        ]:
            self.assertEqual(len(c.group_stories([story(a, "A"), story(b, "B")])), 2, a)

    def test_no_article_is_lost_and_old_bad_groups_come_apart(self):
        bad = story("EU delays AI Act rules for startups", "A")
        bad["also"] = [story("EU enforces AI Act rules for startups", "B")]
        self.assertEqual(len(c.group_stories([bad])), 2)
        many = [story(f"Nvidia unveils Rubin chip for laptops part {n}", src) for n in "xyz" for src in "ABC"]
        out = c.group_stories(many)
        self.assertEqual(sum(1 + len(s["also"]) for s in out), len(many))

    def test_publisher_correction_replaces_old_headline(self):
        feed = [{"name": "A", "url": "a", "ai_only": True}]
        first, _ = c.collect(feed, now=NOW, get=lambda u: rss(("AI firm X commits fraud", "https://a.com/1", "x")))
        later, _ = c.collect(feed, first, now=NOW + 3600, get=lambda u: rss(("Correction: AI firm X cleared", "https://a.com/1", "x")))
        self.assertEqual([(s["title"], s["time"]) for s in later], [("Correction: AI firm X cleared", NOW)])

    def test_bad_link_and_paid_posts_are_skipped(self):
        got = c.parse_feed({"name": "A", "url": "a", "ai_only": True}, rss(
            ("Broken", "http://[bad", "x"), ("Robot demo", "https://a.com/2", "Brought to you by RobotCo"), ("Fine", "https://a.com/3", "x")), NOW)
        self.assertEqual([s["title"] for s in got], ["Fine"])

    def test_company_posts_are_limited(self):
        posts = [story(f"Post {n}", "Lab", NOW - n) for n in range(20)] + [story("News", "A")]
        self.assertEqual(len(c.limit_companies(posts, {"Lab"})), 7)

    def test_story_of_the_day(self):
        def big(title, *others, t=NOW - 7200):
            s = story(title, "A", t)
            s["also"] = [story(title + " " + o, o) for o in others]
            return s
        pick = lambda stories, old=(), now=NOW: [(p["title"], p["newsrooms"]) for p in c.pick_daily(stories, old, now, {"Lab"})]
        self.assertEqual(pick([story("Small", "A"), big("Advert", "Lab")]), [])  # a company blog is not coverage
        self.assertEqual(pick([story("Small", "A"), big("Main", "B", "Lab")]), [("Main", 2)])
        first = c.pick_daily([big("Main", "B")], [], NOW, {"Lab"})
        self.assertEqual(pick([big("Rival", "C", "D"), big("Main", "B")], first), [("Main", 2)])  # not clearly bigger
        self.assertEqual(pick([big("Rival", "C", "D", "E"), big("Main", "B")], first), [("Rival", 4)])
        # A quiet next day keeps showing the last pick instead of promoting a one-site story.
        self.assertEqual(pick([story("Small", "A", NOW + 86000), big("Main", "B")], first, NOW + 86400), [("Main", 2)])

    def test_categories_on_labelled_headlines(self):
        rows = json.loads((c.ROOT / "labelled_headlines.json").read_text(encoding="utf-8"))
        feeds = json.loads((c.ROOT / "feeds.json").read_text(encoding="utf-8"))
        hint = {f.get("source", f["name"]): f.get("hint") for f in feeds}
        got = [c.categorise(r["title"], r["snippet"], hint.get(r["source"])) for r in rows]
        self.assertGreaterEqual(sum(g[0] in r["ok"] for g, r in zip(got, rows)) / len(rows), 0.9)
        self.assertGreaterEqual(sum(("india" in g) == r["india"] for g, r in zip(got, rows)) / len(rows), 0.95)

    def test_layoffs(self):
        for title, want in [("Vanta lays off 16% of staff", True), ("Company cuts 400 jobs", True), ("Flock to lay off 28% of its staff", True),
                            ("OpenAI cuts prices for developers", False), ("AI cuts a week of work to an hour", False)]:
            self.assertEqual(bool(c.LAYOFFS.search(title)), want, title)
        feed = {"name": "F", "url": "f", "ai_only": False}
        got = c.parse_feed(feed, rss(("Shop lays off 50 staff", "https://f.com/1", "x"), ("Bank lays off 90 to fund AI", "https://f.com/2", "x"),
                                     ("Cricket", "https://f.com/3", "x")), NOW)
        self.assertEqual([s["cats"][-1] for s in got], ["layoffs", "layoffs"])
        self.assertEqual(got[0]["cats"], ["layoffs"])

    def test_reader_picks(self):
        items = [story(t, "News") for t in ["Company hiring freshers for AI jobs", "New AI model released", "Scams use deepfakes", "Coding tool for developers"]]
        items.append(story("Lawsuit over ChatGPT and teen suicide", "News"))
        items.append(story("Our hiring drive for new jobs", "Lab"))
        picks = c.pick_for_readers(items, {"Lab"}, NOW)
        for reader, block in picks.items():
            topics = [p["topic"] for p in block["picks"]]
            self.assertEqual(len(topics), len(set(topics)), reader)
            self.assertNotIn("Lab", [p["source"] for p in block["picks"]])
        self.assertNotIn("suicide", str(picks))
        self.assertNotIn("Coding", [p["topic"] for p in picks["office"]["picks"]])

    def test_pages_are_up_to_date(self):
        import pages
        for spec in pages.PAGES:
            self.assertEqual((pages.SITE / spec[0] / "index.html").read_text(encoding="utf-8"), pages.page(*spec), "run: python pages.py")
        self.assertEqual(set(pages.TOPICS) | {"india", "layoffs"}, set(c.LABELS))

    def test_today_in_five(self):
        brief = json.loads((c.ROOT / "site/data/today.json").read_text(encoding="utf-8"))
        self.assertRegex(brief["day"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(len(brief["cards"]), 5)
        colors = (c.ROOT / "site/app.css").read_text(encoding="utf-8")
        for card in brief["cards"]:
            self.assertTrue(all(card[k].strip() for k in ("topic", "title", "text", "why", "source")), card)
            self.assertEqual(c.clean_url(card["url"]), card["url"])
            self.assertIn(f"--{card['color']}:", colors)
            self.assertLessEqual(len(card["title"]), 60, card["title"])
            self.assertTrue(30 <= len(card["text"].split()) <= 60, (len(card["text"].split()), card["title"]))
            self.assertLessEqual(len(card["why"].split()), 25, card["why"])

    def test_every_topic_has_advice(self):
        import readers as r
        for reader, weight in r.WEIGHT.items():
            self.assertEqual({t for t, w in weight.items() if w}, set(r.ADVICE[reader]), reader)
            self.assertEqual(set(weight), set(r.TOPICS))

    def test_repeat_runs_do_not_duplicate_and_one_dead_feed_is_survived(self):
        feeds = [{"name": "Good", "url": "good", "ai_only": False}, {"name": "Dead", "url": "dead"}]

        def get(url):
            if url == "dead":
                raise OSError("down")
            return rss(("New AI model", "https://g.com/1", "x"), ("Cricket score", "https://g.com/2", "x"))

        first, status = c.collect(feeds, now=NOW, get=get)
        again, _ = c.collect(feeds, first, now=NOW + 3600, get=get)
        self.assertEqual([s["title"] for s in first], ["New AI model"])
        self.assertEqual([s["ok"] for s in status], [True, False])
        self.assertEqual(first, again)


if __name__ == "__main__":
    unittest.main()
