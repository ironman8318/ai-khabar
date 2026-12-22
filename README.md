# AI Khabar

A website that collects AI news from RSS feeds every hour, sorts it into categories and links to the original articles. It runs free on GitHub, with no server.

## Put it online

1. Create a **public** GitHub repository and add these files to its `master` branch.
2. Open **Settings > Pages** and set **Source** to **GitHub Actions**.
3. Open **Actions > Update news > Run workflow**.

The site appears at `https://ironman8318.github.io/ai-khabar/` and then updates itself every hour. GitHub sometimes runs scheduled jobs late.

## Change things

| To change | Edit |
|---|---|
| News sources | `feeds.json` |
| Categories and their keywords | `RULES` in `collect.py` |
| How long stories stay | `KEEP_DAYS` in `collect.py` |
| Name, colours, layout | `site/index.html` |

In `feeds.json`, set `ai_only` to `false` for a feed that also carries other news, and only its AI stories are kept. `max` limits how many stories one feed can add per run.

## Story of the day

Each day (India time) the site picks the story that most publishers are covering, and keeps the past week's picks. Today's pick changes only if another story gets at least two more publishers. The rules are in `pick_daily` in `collect.py`. Reports of the same event are grouped by `group_stories`.

Feeds marked `official` are a company's or lab's own posts. When a newsroom covers the same news, its headline leads.

## Picks for students, tech and non-tech workers

`readers.py` holds the topics, how much each kind of reader cares about them, and the tips. Tips are general advice written per topic, so keep them true for any story on that topic.

## Layoffs counter

The big numbers are in `site/data/layoffs.json` with a date and source. They do **not** update by themselves. TrueUp changes daily, and Challenger, Gray & Christmas reports monthly. The layoff news below the counter does update every hour.

## Run it on a computer

```
pip install -r requirements.txt
python collect.py
python -m http.server -d site
```

Then open http://localhost:8000. Run the tests with `python -m unittest`.

## If a source stops working

The run log under **Actions** lists every feed as `ok` or `FAILED`. A failed feed is skipped and the others carry on.

## Content rules

The site shows a headline, a snippet of up to 180 characters and a link. It does not copy articles. Some publishers limit commercial use of their feeds, so check their terms before you add ads.
