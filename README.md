# Race data

Schedule and results files for a running app. A small job looks for new results every hour and publishes them.

- `collect.py` checks which Wikipedia results pages changed and reads only those. `parser.py` turns a page into races and leaves out anything that looks wrong.
- `collect_links.py` looks on host schools' schedule pages for live results, streams and meet guides, once a day or every three hours around a meet. It follows robots.txt, keeps links only, and skips any it can't match to a meet's name and date. It also reads the meet lists of timing companies that allow it, every three to six hours, for links and meets we don't have. A new meet goes into `data/added.json`, and so to phones, when the list gives its name, its date in a known year and a place, and its page opens (`auto.py`). Unsure ones are listed in `data/links_check.json`. Add a checked one to `data/links_ok.json` to use it.
- `collect_news.py` reads organizers' news pages once a day. A runner goes on a start list (`data/runners.json`) only when the organizer's own headline names them and exactly one event. It opens an issue listing everything added to the app since the last one, and what a person has to decide.
- `build_site.py` adds those links to the schedule and builds the published folder.
- `data/schedule.json`, `known.json` and `shipped.json` come from the app's publish step. Don't edit them here.

Results are from [Wikipedia](https://en.wikipedia.org) and are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Each race links to its page. They were converted to a table of names, countries, places and times.
