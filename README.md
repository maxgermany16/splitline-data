# Race data

Schedule and results files for a running app. A small job looks for new results every hour and publishes them.

- `collect.py` checks which Wikipedia results pages changed and reads only those. `parser.py` turns a page into races and leaves out anything that looks wrong.
- `build_site.py` builds the published folder.
- `data/schedule.json`, `known.json` and `shipped.json` come from the app's publish step. Don't edit them here.

Results are from [Wikipedia](https://en.wikipedia.org) and are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Each race links to its page. They were converted to a table of names, countries, places and times.
