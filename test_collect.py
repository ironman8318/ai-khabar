"""Run: python -m unittest"""
import unittest

import collect as c

NOW = 1_800_000_000


def rss(*items):
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description></item>" for t, u, d in items)
    return f'<rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def story(title, source, t=NOW, url=None):
    return {"title": title, "source": source, "time": t, "url": url or f"https://{source}.com/{abs(hash(title))}", "also": []}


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

    def test_same_story_merged_different_story_kept(self):
        out = c.merge_duplicates([
            story("Anthropic releases new Sonnet and Opus models", "a", NOW - 60),
            story("Anthropic releases new Opus and Sonnet models today", "b"),
            story("OpenAI releases new speech models", "b"),
        ])
        self.assertEqual(len(out), 2)
        merged = next(s for s in out if "Anthropic" in s["title"])
        self.assertEqual((merged["source"], [x["source"] for x in merged["also"]]), ("a", ["b"]))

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
