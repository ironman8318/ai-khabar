# Khabar sites

All the aggregator websites live in this one repo. Each has its own folder in `sites/`.

| Site | Folder | Address |
|---|---|---|
| AI Khabar | `sites/ai-khabar` | https://ironman8318.github.io/ai-khabar/ |
| My money rules | `sites/money-rules` | https://ironman8318.github.io/ai-khabar/money/ |

## Add a new site

1. Make `sites/NAME/site/` with an `index.html` in it. Use relative links, such as `./app.css`.
2. Add a line to `sites.json`: the folder name, and the path it should have in the address.
3. If it collects its own news, add its script to `.github/workflows/update.yml`, next to the AI Khabar one.
4. Push to `master`. It goes live with the others.

## How it is published

`.github/workflows/update.yml` runs twice an hour and on every push to `master`. It runs the tests, collects the AI news, puts all the sites together with `assemble.py` and publishes them on GitHub Pages. If one site's tests fail, none of them update until it is fixed; the last good version stays online.
