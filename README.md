# Race data

Schedule and results files for a running app. A small job looks for new results every hour and publishes them.

- `collect.py` checks which Wikipedia results pages changed and reads only those. `parser.py` turns a page into races and leaves out anything that looks wrong.
- `collect_links.py` looks on host schools' schedule pages for live results, streams and meet guides, once a day or every three hours around a meet. It follows robots.txt, keeps links only, and skips any it can't match to a meet's name and date. It also reads the meet lists of timing companies that allow it, once a day, for links only. Unsure ones are listed in `data/links_check.json`. Add a checked one to `data/links_ok.json` to use it.
- `collect_news.py` reads organizers' news pages once a day for runners not on a start list yet, and timers' lists for meets we don't have. It opens an issue with what's new. Nothing in it reaches the app until a person adds it.
- `build_site.py` adds those links to the schedule and builds the published folder.
- `data/schedule.json`, `known.json` and `shipped.json` come from the app's publish step. Don't edit them here.

Results are from [Wikipedia](https://en.wikipedia.org) and are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Each race links to its page. They were converted to a table of names, countries, places and times.
