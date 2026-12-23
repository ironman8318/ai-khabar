# AI Khabar

A website that collects AI news from RSS feeds every hour, sorts it into categories and links to the original articles. It runs free on GitHub, with no server.

## Put it online

1. Create a **public** GitHub repository and add these files to its `master` branch.
2. Open **Settings > Pages** and set **Source** to **GitHub Actions**.
3. Open **Actions > Update news > Run workflow**.

The site appears at `https://ironman8318.github.io/ai-khabar/` and then updates itself about every hour. GitHub sometimes delays or skips a scheduled run, so there are two slots an hour. If the news is more than 4 hours old, the site says so.

## Change things

| To change | Edit |
|---|---|
| News sources | `feeds.json` |
| Categories and their keywords | `RULES` in `collect.py` |
| How long stories stay | `KEEP_DAYS` in `collect.py` |
| Colours and layout | `site/app.css`, then run `python pages.py`. It follows the same design as the Khabar Hub sites: one site colour, Baloo 2 for titles, Anek Latin for headlines |
| What each page shows | `site/app.js`, then run `python pages.py` |
| Page names, menus, footer | `pages.py`, then run it |

In `feeds.json`, set `ai_only` to `false` for a feed that also carries other news, and only its AI stories are kept. `max` limits how many stories one feed can add per run.

## Pages

Home, Today in 5, Latest, For you, India, Layoffs, Topics (one page per subject), Story of the day and Search. `pages.py` writes the HTML files, so don't edit those by hand.

## Visit counter

Put your GoatCounter code in `COUNTER` in `pages.py`, then run `python pages.py`. Your numbers are at `https://CODE.goatcounter.com`. It also counts taps that open a story. It uses no cookies, so it cannot tell you exactly who came back.

## Today in 5

The five swipe cards are in `site/data/today.json`: a date and five cards, each with a topic, headline, 30 to 60 words, one line on why it matters, and the source link. They are written from the articles, not collected automatically. When the date is more than a day old, the link to them disappears from the home page.

## Story of the day

Each day (India time) the site picks the story that most news sites are covering, and keeps the past week's picks. Company blogs do not count. A story needs at least two news sites, so on a quiet day the last pick stays up. Today's pick changes only if another story gets at least two more news sites. The rules are in `pick_daily` in `collect.py`. Reports of the same event are grouped by `group_stories`.

Two reports are never joined if they name different companies, give different figures or say opposite things (`conflict` in `collect.py`).

Feeds marked `official` are a company's or university's own posts. When a newsroom covers the same news, its headline leads. Only the newest 6 posts per company are kept, and they carry a "Company post" label.

## Checking the categories

`labelled_headlines.json` holds 176 real headlines with their correct categories. The tests fail if fewer than 90% come out right, so add headlines there when you change the rules.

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

The run log under **Actions** lists every feed as `ok` or `FAILED`. A failed feed is skipped and the others carry on. If more than 30% fail, the run is marked failed after publishing and GitHub emails you (`health.py`).

## Content rules

The site shows a headline, a snippet of up to 180 characters and a link. It does not copy articles. Some publishers limit commercial use of their feeds, so check their terms before you add ads.
