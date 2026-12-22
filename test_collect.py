"""Run: python -m unittest"""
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

    def test_story_of_the_day(self):
        small, big = story("Small", "A", NOW - 60), story("Big", "A", NOW - 7200)
        big["also"] = [story("Big too", "B")]
        first = c.pick_daily([small, big], [], NOW)
        self.assertEqual((first[0]["title"], first[0]["day"]), ("Big", c.day_of(NOW)))
        rival = story("Rival", "C")
        rival["also"] = [story("r", "D"), story("r", "E")]
        self.assertEqual(c.pick_daily([rival, big], first, NOW)[0]["title"], "Big")  # not clearly bigger
        rival["also"].append(story("r", "F"))
        self.assertEqual(c.pick_daily([rival, big], first, NOW)[0]["title"], "Rival")
        tomorrow = c.pick_daily([small, big], first, NOW + 86400)
        self.assertEqual([p["title"] for p in tomorrow], ["Small", "Big"])  # never the same pick twice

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
