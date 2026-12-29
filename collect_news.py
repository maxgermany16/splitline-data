"""Once a day, looks at organizers' news pages for new runners, and writes data/news.md: a list of everything that went
into the app since the last one, and of what a person has to decide. No file when nothing is new.

A runner is added without a person only when the organizer's own headline names them and exactly one event (see auto.py).
Only headlines, links and the names of runners already in the app are kept. robots.txt is followed."""
import json, os, re, sys, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from urllib.parse import unquote, urldefrag, urljoin, urlsplit
from lxml import html
from auto import runners_of
from collect_links import DATA, PLAIN, WHEN, allowed, dates, fetch, on, site_of, words

# Page to read, and the meets it is about. None means a page about many meets.
NEWS = {
    'https://www.millrosegames.org/current-news': ['us-millrose'], 'https://www.nbindoorgrandprix.com/news/': ['us-nbgp'],
    'https://www.chevronhoustonmarathon.com/news/': ['houston'], 'https://www.baa.org/news-stories/': ['boston'], 'https://www.baa.org/press-media/': ['boston'],
    'https://www.diamondleague.com/news/': None, 'https://www.usatf.org/news': None, 'https://www.preclassic.com/news': ['dl-eugene'],
    'https://citiusmag.com/articles': None,   # headlines and links only, like the rest
    'https://www.athletics.com.au/news/': ['melbourne'], 'https://www.generali-berlin-marathon.com/en/news-media/news': ['berlin'],
    'https://www.marathon.tokyo/en/news/': ['tokyo'], 'https://www.chicagomarathon.com/about/press/': ['chicago'], 'https://www.mccourtfoundation.org/blog/': ['la'],
    'https://www.eugenemarathon.com/': ['eugene-m'], 'https://grandmasmarathon.com/media/': ['grandmas'], 'https://www.tcssydneymarathon.com/blog': ['sydney'],
    'https://www.dubaimarathon.org/news/': ['dubai'], 'https://www.dubaimarathon.org/news/elite-men-athletes/': ['dubai'], 'https://www.dubaimarathon.org/news/elite-women-athletes/': ['dubai'],
    'https://www.tcsamsterdammarathon.nl/en/news': ['amsterdam'], 'https://haspa-marathon-hamburg.de/en/news/': ['hamburg'], 'https://www.vienna-marathon.com/?go=news': ['vienna'],
    'https://www.runottawa.ca/torw/media/news/': ['ottawa'], 'https://www.milanomarathon.it/en/category/news-en/': ['milan'], 'https://youraustinmarathon.com/news/': ['austin'], 'https://runsra.org/media/': ['cim'],
}
FIELD = re.compile(r'\b(elites?|pro fields?|professional|start ?lists?|line-?ups?|headlin\w+|star-studded|entry list|mile|sprint|hurdles|withdr\w+|scratch\w*|\d+ ?m)\b', re.I)
OLD_NEWS = re.compile(r'\b(vote|voted|flashback|recap|merch\w*|photo of|moment of|of the year|podcast|newsletter|wish(es)?)\b', re.I)
PER_PAGE = 8; OLD = 45


def title_of(a, url):
    t = re.sub(r'\s+', ' ', a.text_content()).strip() or (a.get('aria-label') or a.get('title') or '').strip()
    if len(t.split()) >= 4: return t[:140]
    slug = [s for s in unquote(urlsplit(url).path).split('/') if s]; slug = re.sub(r'\.\w+$', '', slug[-1]) if slug else ''
    return re.sub(r'[-_]+', ' ', slug).strip()[:140] if len(re.split(r'[-_]+', slug)) >= 4 else ''


def articles(doc, base):
    """Every link on the page that reads like a headline: {url: headline}. Menus are there on the first visit, so they are never new."""
    out = {}
    for a in doc.iter('a'):
        try: url = urldefrag(urljoin(base, (a.get('href') or '').strip()))[0]
        except ValueError: continue
        if urlsplit(url).scheme not in ('http', 'https') or on(urlsplit(url).hostname or '', ('facebook.com', 'instagram.com', 'x.com', 'twitter.com', 'youtube.com', 'linkedin.com')): continue
        t = title_of(a, url)
        if t and len(t) > len(out.get(url, '')): out[url] = t
    have = {' '.join(words(t)) for t in out.values()}
    for e in doc.iter('h1', 'h2', 'h3', 'h4'):   # some post the headline first and link the story later
        t = re.sub(r'\s+', ' ', e.text_content()).strip()[:140]; key = ' '.join(words(t))
        if len(t.split()) >= 5 and key not in have and not any(x.tag == 'a' for x in [*e.iter(), *e.iterancestors()]): out[f'{base}#{key.replace(" ", "-")[:60]}'] = t; have.add(key)
    return out


def published(body, doc):
    """The day a story came out, or None. Lists often show old stories as if they were new."""
    raw = body.decode('utf-8', 'ignore')
    if m := re.search(r'"datePublished"\s*:\s*"(20\d\d-\d\d-\d\d)', raw) or re.search(r'published_time"[^>]*content="(20\d\d-\d\d-\d\d)', raw) or re.search(r'<time[^>]*datetime="(20\d\d-\d\d-\d\d)', raw): return m[1]
    for m in WHEN.finditer(re.sub(r'\s+', ' ', ' '.join(doc.itertext()))[:3000]):
        day = min(dates(m[0], int(m[4])), default='9') if m[4] else '9'
        if day <= date.today().isoformat(): return day   # a later one is the race itself
    return None


def named(text, people):
    """Runners in the app whose full name is in the text, accents or not."""
    flat = ' ' + ' '.join(words(text)) + ' '
    return sorted(n for n, w in people.items() if f' {w} ' in flat)


def about(title, meets, today):
    """Which coming meets a headline names, for pages that cover many."""
    got = set(words(title)); return [m['id'] for m in meets if m['end'] >= today and (t := set(words(m['name'])) - PLAIN - {'marathon', 'half', 'usatf'}) and t <= got and ('marathon' not in words(m['name']) or 'marathon' in got)][:3]


def stale(title, url, ids, meets):
    """Stories that can't be about the coming meet: last year's, votes and shop news."""
    if OLD_NEWS.search(title): return True
    years = {int(y) for y in re.findall(r'(?<!\d)20\d\d(?!\d)', title + ' ' + urlsplit(url).path)}; due = {int(m['start'][:4]) for m in meets if m['id'] in (ids or [])}
    return bool(years and due and max(years) < min(due) and not re.search(r'/20\d\d/\d\d?/', url))


def clean(body):
    doc = html.fromstring(body, parser=html.HTMLParser(encoding='utf-8'))
    for e in doc.xpath('//script|//style|//noscript|//comment()|//nav|//footer'):
        if e.getparent() is not None: e.drop_tree()
    return doc


def app_id(name):
    """The app's id for a runner. Has to match athleteId in mobile/src/lib/id.ts."""
    s = ''.join(c for c in unicodedata.normalize('NFD', name) if not unicodedata.combining(c)).lower()
    return 'a-' + re.sub(r'[\W_]+', '-', re.sub(r"[’']", '', s)).strip('-')


def write_up(found, meets, broken, new=None):
    """The emailed list: what went into the app by itself, then what a person has to decide. `new` holds the first part."""
    new = new or {}; by = {m['id']: m for m in meets}; esc = lambda s: re.sub(r'([\\`*_\[\]<>#|@])', r'\\\1', s); name = lambda i: esc(by[i]['name']) if i in by else i
    day = lambda s: date.fromisoformat(s).strftime('%b %-d, %Y'); out = []
    def part(title, rows, most=150):
        if rows: out.extend([f'\n### {title} ({len(rows)})\n', *rows[:most], *([f'- and {len(rows) - most} more'] if len(rows) > most else [])])
    if any(new.values()): out.append('## Added to the app')
    part('Meets', [f"- **{esc(m['name'])}**, {day(m['start'])}, {esc(m['city'])}: [results page]({m['results']})" for m in new.get('meets', [])])
    part('Runners', [f"- **{esc(f['name'])}** in the {f['division'].lower()}'s {f['event']}, {name(f['meet'])}: [source]({f['source']})" for f in new.get('runners', [])])
    part('Links', [f"- **{name(i)}** {dict(results='live results', watch='where to watch', info='meet info')[k]}: {url}" for i, k, url in new.get('links', [])])
    part('Results', [f'- {esc(x)}' for x in new.get('results', [])])
    ask = [f for f in found if f['kind'] == 'news']
    if ask or new_unsure(new): out.append('\n## Not added: needs a look')
    rows = []
    for f in ask:
        where = ', '.join(esc(by[i]['name']) for i in f['meets'] or [] if i in by) or 'Meet not certain'
        rows.append(f"- **{where}:** [{esc(f['title'])}]({f['url']})" + (f" ({f['day']})" if f.get('day') else '') + (f"\n  - Named in the story, but not on our start list: {', '.join(f['names'])}" if f['names'] else ''))
    part('News about runners', rows)
    part('Meets', [f"- [{esc(x['name'])}]({x['url']}): {esc(x['why'])}" for x in new_unsure(new)])
    part('Pages that have stopped working', [f'- {u} ({w})' for u, w in broken])
    return '\n'.join(['To change anything here, tell Claude.\n', *out]) + '\n' if out else ''


def new_unsure(new): return new.get('unsure', [])


def since(state, added, links, results):
    """What the other job has put in the app since the last list, and what it wasn't sure of. Remembers it all in `state`."""
    told = state.setdefault('told', {}); first = 'links' not in told; had = lambda k: set(told.get(k, []))
    now = dict(meets=[m['id'] for m in added.get('meets', [])], unsure=[x['url'] for x in added.get('unsure', [])], links=[f"{i}|{k}|{v['url']}" for i, x in links.items() for k, v in x.items()], results=[r['id'] for r in results])
    new = dict(meets=[m for m in added.get('meets', []) if m['id'] not in had('meets')], unsure=[x for x in added.get('unsure', []) if x['url'] not in had('unsure')],
        links=[] if first else [x.split('|', 2) for x in now['links'] if x not in had('links')], results=[] if first else sorted({f"{r['meet']}, {r['division']}'s {r['event']}" for r in results if r['id'] not in had('results')}))
    for k, v in now.items(): told[k] = sorted(set(v) | (had(k) if k in ('unsure', 'meets') else set()))
    return new


def main():
    load = lambda n, d: json.load(open(os.path.join(DATA, n), encoding='utf-8')) if os.path.exists(os.path.join(DATA, n)) else d
    schedule = load('schedule.json', None) or sys.exit('data/schedule.json is missing.'); state = load('news_state.json', dict(pages={})); now = datetime.now(timezone.utc).replace(microsecond=0); today = now.date()
    meets = schedule['meets']; ends = {m['id']: m['end'] for m in meets}; lists = {}
    for r in schedule.get('races', []): lists.setdefault(r['race']['meetId'], set()).update(x['name'] for x in r['list'])
    people = {n: ' '.join(words(n)) for n in set(load('known.json', {}).get('pages', {}).values()) | set().union(*lists.values(), set()) if len(words(n)) > 1}
    pages = {**{u: 'news' for u, ids in NEWS.items() if ids is None or any(ends.get(i, '') >= today.isoformat() for i in ids)}}
    def visit(u):
        try:
            if not allowed(u): return 'robots.txt says no', None
            body, final = fetch(u, 6_000_000); doc = clean(body)
            return None, (articles(doc, final), named(doc.text_content(), people))
        except Exception as e: return str(e)[:100], None
    def article(url):
        try:
            if '#' in url or not allowed(url): return [], None
            body = fetch(url)[0]; doc = clean(body); return named(doc.text_content(), people), published(body, doc)
        except Exception: return [], None
    def site(us):
        out = []
        for n, u in enumerate(us):
            time.sleep(10 if n else 0); why, got = visit(u); p = state['pages'].get(u); extra = {}
            if got and p and pages[u] == 'news':
                for url, t in [(url, t) for url, t in got[0].items() if url not in p['seen']][:PER_PAGE]: time.sleep(2); extra[url] = article(url)
            out.append((u, why, got, extra))
        return out
    by_host = {}
    for u in pages: by_host.setdefault(site_of(u), []).append(u)
    found, broken, told = [], [], set(); runners = load('runners.json', dict(runners=[])); sure, facts = [], load('known.json', {}).get('people', {}); by = {m['id']: m for m in meets}
    listed = {(r['race']['meetId'], r['race']['event'], r['race']['division'], x['id']) for r in schedule.get('races', []) for x in r['list']} | {(f['meet'], f['event'], f['division'], f['id']) for f in runners['runners']}
    with ThreadPoolExecutor(6) as pool: results = [x for r in pool.map(site, by_host.values()) for x in r]
    for u, why, got, extra in results:
        p = state['pages'].get(u); first = p is None
        if why or not got[0] and not first and p['seen']:
            p = state['pages'].setdefault(u, dict(seen={}, names=[])) if not first else dict(seen={}, names=[]); state['pages'][u] = p; why = why or 'nothing on it'
            p.setdefault('failing', today.isoformat())
            if date.fromisoformat(p['failing']) == today - timedelta(days=7): broken.append((u, why))
            if first: p['fresh'] = True   # never read, so its first good visit is not news
            print('not read', u, why); continue
        first = first or p.pop('fresh', False); p = p or dict(seen={}, names=[]); p.pop('failing', None); links, names = got; ids = NEWS.get(u); on_list = set().union(*(lists.get(i, set()) for i in ids or []), set())
        if not first:
            for url, t in links.items():
                if url in p['seen'] or url in told: continue
                about_ids = ids or about(t, meets, today.isoformat()); have = set().union(*(lists.get(i, set()) for i in about_ids), set())
                inside, day = extra.get(url, ([], None))
                if stale(t, url, about_ids, meets) or day and day < (today - timedelta(days=OLD)).isoformat(): continue
                # Only an organizer's page about one coming meet can add a runner by itself.
                put = [dict(meet=ids[0], event=e, division=d, id=app_id(n), name=n, team=c, source=url, at=now.isoformat()) for n, c, d, e in runners_of(t, by[ids[0]], facts)] if ids and len(ids) == 1 and by[ids[0]]['start'] > today.isoformat() else []
                put = [f for f in put if (f['meet'], f['event'], f['division'], f['id']) not in listed]
                sure += put; listed |= {(f['meet'], f['event'], f['division'], f['id']) for f in put}; have |= {f['name'] for f in put}
                # A page about many meets shows the same star names beside every story, so those don't count.
                inside = [n for n in inside if ids or n not in names]; who = [n for n in {*inside, *named(t, people)} if n not in have]
                if about_ids and (who or FIELD.search(t)) or not ids and FIELD.search(t) and who: found.append(dict(kind='news', url=url, title=t, day=day, meets=about_ids, names=sorted(who)[:25])); told.add(url)
            if pages[u] == 'news':   # a start list page gains names without gaining links
                seen_now = {n for f in found for n in f.get('names', [])}; more = [n for n in names if n not in p['names'] and ids and n not in on_list and n not in seen_now]
                if more: found.append(dict(kind='news', url=u, title='New names on this page', meets=ids, names=more[:25]))
        p['seen'] = {**{k: v for k, v in p['seen'].items() if k in links or v > (today - timedelta(days=120)).isoformat()}, **{k: today.isoformat() for k in links}}; p['names'] = names; state['pages'][u] = p
    for u in list(state['pages']):
        if u not in pages: del state['pages'][u]
    if sure: runners['runners'] += sure; runners['made'] = now.strftime('%Y-%m-%dT%H:%M:%SZ'); json.dump(runners, open(os.path.join(DATA, 'runners.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    added = load('added.json', {}); new = dict(since(state, added, load('links.json', {}).get('links', {}), load('results.json', {}).get('races', [])), runners=sure)
    text = write_up(found, meets + added.get('meets', []), broken, new); f = os.path.join(DATA, 'news.md')
    if text: open(f, 'w', encoding='utf-8').write(text[:60000])
    elif os.path.exists(f): os.remove(f)
    json.dump(state, open(os.path.join(DATA, 'news_state.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    print(f'{len(results)} pages, {len(found)} to look at, {sum(len(v) for v in new.values())} new, {len(broken)} newly broken'); print(text)


if __name__ == '__main__': main()
