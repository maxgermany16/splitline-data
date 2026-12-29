"""Looks on schools' own schedule pages for live results, streams and meet guides, and writes data/links.json.

Only the links are kept. A link counts when the page's own row for it has the meet's date and its name.
Anything less certain goes in `check` for a person to look at, never to phones: a wrong link is worse than none.
Pages are opened one at a time, once a day, or every three hours around a meet, and robots.txt is followed.
Timing companies' own meet lists are read every three to six hours, for links and new meets only, never the results on them."""
import json, os, re, subprocess, sys, tempfile, time, unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from lxml import html

HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, 'data')
AGENT = 'meet-link-reader/1.0'; AHEAD = 45; PER_RUN = 120; MAX_PAGE = 4_000_000
NOT_HOSTS = ('ncaa.com', 'naia.org', 'worldathletics.org', 'usatf.org')
MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
WHEN = re.compile(r'\b(jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?!\d)(?:\s*[-–]\s*(\d{1,2})(?![\d:]))?(?:,?\s+(20\d\d))?|\b(\d{1,2})/(\d{1,2})(?:/(20\d\d|\d\d))?\b', re.I)
# Words that don't tell two meets apart.
PLAIN = set('the a at of and vs in on for invitational invite classic open meet track field indoor outdoor championships challenge relays university college memorial day home tba'.split())
SAME = {'invite': 'invitational', 'invitational': 'invitational', 'championship': 'championships', 'univ': 'university', 'st': 'state', 'relay': 'relays'}
RESULTS = re.compile(r'\b(live (results|stats|timing|scoring)|results?|stats)\b', re.I)
INFO = re.compile(r'\b(meet (info|information|packet|guide|central|page|schedule)|(technical|team) (packet|guide)|information packet)\b', re.I)
WATCH = re.compile(r'\b(watch|live ?stream|stream|video|flotrack|espn\+?|b1g\+|peacock|youtube)', re.I)
CHANNELS = [('flotrack.org', 'FloTrack'), ('flosports.link', 'FloTrack'), ('espn.com', 'ESPN'), ('bigtenplus.com', 'B1G+'), ('peacocktv.com', 'Peacock'), ('youtube.com', 'YouTube'), ('youtu.be', 'YouTube')]
# Season stats, recaps and shops use the same words. TFRRS is an archive, not a live page.
NEVER = ('tfrrs.org', 'facebook.com', 'instagram.com', 'x.com', 'twitter.com', 'ticketmaster.com', 'paciolan.com', 'google.com', 'apple.com', 'directathletics.com')

# Timers whose own list of meets may be read, and what their links to one meet look like.
# Left out on purpose: PT Timing, Leone and RTSPT say no to automated readers, and AthleticLIVE's terms don't allow it.
TIMERS = {
    'https://www.flashresults.com/results.htm': r'flashresults\.com/20\d\d_Meets/',
    'https://lancertiming.com/': r'lancer\.trackscoreboard\.com/meets/\d',   # Boston University and The TRACK at New Balance
    'https://wayzataresults.com/results/indoor-track/': r'wayzataresults\.com/results/\d',
    'https://wayzataresults.com/results/outdoor-track/': r'wayzataresults\.com/results/\d',
    'https://wayzataresults.com/results/cross-country/': r'wayzataresults\.com/results/\d',
    'https://www.blacksquirreltiming.com/indoor-results': r'blacksquirrelresults\.com/20\d\d/|results\.blacksquirreltiming\.com/meets/\d',
    'https://www.blacksquirreltiming.com/outdoor-results': r'blacksquirrelresults\.com/20\d\d/|results\.blacksquirreltiming\.com/meets/\d',
    'https://www.finishedresults.com/schedule': r'finishedresults\.com/meets/\d',
    'https://www.finishedresults.com/results': r'finishedresults\.com/meets/\d',
    'https://www.cfpitiming.com/': r'cfpitiming\.com/20\d\d_',
    'https://www.accuracetiming.com/': r'accuracetiming\.com/(r/\d|meets/\d)',
    'https://www.timinginc.com/results/': r'live\.timinginc\.com/meets/\d',
    'https://www.802timing.com/': r'802\.anet\.live/\w',
    'https://www.mercurytiming.com/schedule-results': r'live\.mercurytiming\.com/meets/\d',
}
YOUNG = re.compile(r'\b(hs|high school|middle school|youth|jv|junior varsity|k-?8|masters)\b', re.I)
DAYS = 'mon tue wed thu fri sat sun'.split()
WEEKDAY = re.compile(r'\b(mon|tue|wed|thu|fri|sat|sun)(?:s|nes|rs|ur)?(?:day)?\b', re.I)


def words(s):
    s = unicodedata.normalize('NFD', s); s = ''.join(c for c in s if not unicodedata.combining(c)).lower().replace('’', "'").replace("'s", '').replace("'", '')
    return [SAME.get(w, w) for w in re.findall(r'[a-z0-9]+', re.sub(r'\b(?:[a-z]\.){2,}', lambda m: m[0].replace('.', ''), s))]


def on(host, names): return any(host == n or host.endswith('.' + n) for n in names)


def dates(text, year):
    """Every day named in the text. A date without a year is taken as `year`."""
    out = set()
    for m in WHEN.finditer(text):
        if m[1]: mo, d, last, y = MONTHS.index(m[1][:3].lower()) + 1, int(m[2]), int(m[3] or m[2]), int(m[4] or year)
        else: mo, d, last, y = int(m[5]), int(m[6]), int(m[6]), int(m[7] or year)
        if y < 100: y += 2000
        for n in range(d, last + 1 if d <= last <= d + 6 else d + 1):
            try: out.add(date(y, mo, n).isoformat())
            except ValueError: pass
    return out


def kind(label, url):
    """What a link is for: (kind, extra), or None. A bare home page says nothing about one meet."""
    u = urlsplit(url); host = (u.hostname or '').lower()
    if u.scheme not in ('http', 'https') or on(host, NEVER) or len(url) > 900 or re.search(r'[\s"<>\\]', url): return None
    deep = len(u.path.strip('/')) > 0
    for h, name in CHANNELS:
        if on(host, [h]): return ('watch', name) if h in ('flosports.link', 'youtu.be') and deep or re.search(r'/(events?|live|watch|player|game)\b.*[\d=]', u.path + '?' + u.query) else None
    if re.search(r'\.(jpe?g|png|gif|ics)$', u.path, re.I): return None
    if RESULTS.search(label): return ('results', None) if re.search(r'\d', u.path + u.query) and not re.search(r'statbroadcast\.php\?gid=', url) else None
    if INFO.search(label): return ('info', None) if deep else None
    return None


def fits(meet, row, hosted):
    """'yes' when every word of the meet's name is in the row (the date already says indoor or outdoor), 'maybe' when only the telling ones are."""
    name = [w for w in words(meet['name']) if w not in ('the', 'of', 'and', 'at', 'indoor', 'outdoor')]; row = set(row)
    if all(w in row for w in name): return 'yes'
    telling = [w for w in name if w not in PLAIN]
    return 'maybe' if hosted and telling and all(w in row for w in telling) else None


def this_year(meet, row, url, heading):
    """Whether a timer's row is about this year's meet. True, False, or None when nothing says."""
    first, last = date.fromisoformat(meet['start']), date.fromisoformat(meet['end']); season = first.year + (first.month >= 8)
    years = {int(y) for y in re.findall(r'\b20\d\d\b', row)} | {2000 + int(y) for y in re.findall(r'\b20\d\d-(\d\d)\b(?!-)', row)}   # "2026-27"
    if years: return first.year in years
    days = {DAYS.index(d[:3].lower()) for d in WEEKDAY.findall(row)}
    if days: return days <= {(first + timedelta(days=n)).weekday() for n in range((last - first).days + 1)}
    if m := re.search(r'(?<!\d)20\d\d(?!\d)', urlsplit(url).path): return int(m[0]) == season   # timers name folders after the season
    return first.year == heading or None if heading else None


def headings_of(doc):
    """The year in the nearest heading above each part of a page, such as "February 2027"."""
    out, year = {}, None
    for e in doc.iter():
        t = (e.text or '').strip() if isinstance(e.tag, str) else ''
        if e.tag != 'a' and (m := re.fullmatch(r'(?:[A-Za-z]+\.?\s+)?(20\d\d)', t)): year = int(m[1])
        out[e] = year
    return out


def splits(row):
    """Where one date ends and a separate one follows. "Feb 5 - Feb 6" is a single date."""
    stamps = list(WHEN.finditer(row))
    return [a.end() for a, b in zip(stamps, stamps[1:]) if not re.fullmatch(r'[\s,–-]*(20\d\d)?[\s,–-]*(to)?\s*', row[a.end():b.start()])]


def flat_rows(doc, base, timer):
    """For lists where a meet's title and its link share no box: the text since the last meet's link, and that meet's links."""
    out, text = [], []
    def walk(e):
        if not isinstance(e.tag, str): return
        url = urldefrag(urljoin(base, (e.get('href') or '').strip()))[0] if e.tag == 'a' else ''
        if url and re.search(timer, url):
            row = re.sub(r'\s+', ' ', ' '.join(text)).strip()[-400:]; text.clear()
            if WHEN.search(row): out.append((row[(splits(row) or [0])[-1]:].strip(' ,-'), [e]))
            elif out: out[-1][1].append(e)   # another link for the same meet
            return
        if e.text: text.append(e.text)
        for c in e:
            walk(c)
            if c.tail: text.append(c.tail)
    walk(doc); return {a: (row, len({x.get('href') for x in links})) for row, links in out for a in links}


def timed(meet, row, url, heading):
    """How sure a timer's row is about a meet: 'yes', 'maybe' or None. Timers cover the whole country, so the place counts too."""
    f = fits(meet, words(row), True); year = this_year(meet, row, url, heading)
    if not f or year is False: return None
    place = {w for w in words(f"{meet.get('city') or ''} {meet.get('venue') or ''}") if len(w) > 3 and w not in PLAIN | {'track', 'center', 'indoor', 'stadium', 'complex', 'facility', 'state', 'north', 'south'}}
    telling = {w for w in words(meet['name']) if w not in PLAIN}; one = not splits(row)
    here = place & set(words(row)); two = len(telling) > 1
    # "Liz Wuertz Indoor Meet" at Wartburg on the day is our Liz Wuertz Invite
    sure = (f == 'yes' and (here or two) or here and two) and year and one and (YOUNG.search(meet['name']) or not YOUNG.search(row))
    return 'yes' if sure else 'maybe'


def read(body, base, meets, timer=None):
    """Links for the given meets on one page: (sure, unsure, rows), the last being meets the page lists at all."""
    doc = html.fromstring(body, parser=html.HTMLParser(encoding='utf-8')); sure, unsure, rows = [], [], set(); cache = {}
    for e in doc.xpath('//script|//style|//noscript|//comment()'):
        if e.getparent() is not None: e.drop_tree()
    headings = headings_of(doc) if timer else {}
    def text(e):
        if e not in cache: cache[e] = re.sub(r'\s+', ' ', ' '.join([*e.itertext(), *(x for x in (e.get('aria-label'), e.get('title')) if x)])).strip()
        return cache[e]
    flat = flat_rows(doc, base, timer) if timer else {}
    def match(t, a=None, url=None):
        got = words(t); out = []
        for m in meets:
            days = dates(t, int(m['start'][:4]))
            # One date outside the meet means the text covers more than this meet.
            if days and all(m['start'] <= d <= m['end'] for d in days):
                f = timed(m, t, url, headings.get(a)) if timer else fits(m, got, same_site(m['site'], base))
                if f: out.append((f, m))
        yes = [m for f, m in out if f == 'yes']
        if yes:   # "Colorado Invitational" also fits a row for "Colorado Invitational Last Chance"
            most = max(len(words(m['name'])) for m in yes); yes = [m for m in yes if len(words(m['name'])) == most]
            return 'yes', yes
        return 'maybe', [m for _, m in out]
    for a in doc.iter('a'):
        try: url = urldefrag(urljoin(base, (a.get('href') or '').strip()))[0]
        except ValueError: continue
        label = text(a) + ' ' + ' '.join(i.get('alt') or '' for i in a.iter('img')); k = kind(label, url)
        if timer:
            if not re.search(timer, url): continue
            url, k = base if on(urlsplit(url).hostname, ['blacksquirrelresults.com']) else re.sub('^http:', 'https:', url), ('results', None)   # that address has no https
        if not k and RESULTS.search(label) is None and not WATCH.search(label): continue
        e, hit = a, None
        for _ in range(9):
            t = text(e)
            if len(t) > 1500: break
            if WHEN.search(t):
                if timer and splits(t): break   # several meets, not one row
                hit = match(t, a, url)
                if hit[1] or len(dates(t, 2000)) > 3: break
            e = e.getparent()
            if e is None: break
        if not hit and a in flat:
            t, n = flat[a]; hit = match(t, a, url)
            if n > 1: hit = ('maybe', hit[1])
        if not hit or not hit[1]: continue
        rows.update(m['id'] for m in hit[1])
        if not k: continue
        found = [dict(meet=m['id'], kind=k[0], url=url, **({'name': k[1]} if k[1] else {})) for m in hit[1]]
        (sure if hit[0] == 'yes' and len(found) == 1 else unsure).extend(dict(f, **({} if hit[0] == 'yes' and len(found) == 1 else {'row': (t if a in flat else text(e))[:200]})) for f in found)
    if timer:   # a live page beats a PDF of the same meet
        live = {f['meet'] for f in sure if not f['url'].lower().endswith('.pdf')}; sure = [f for f in sure if f['meet'] not in live or not f['url'].lower().endswith('.pdf')]
    return sure, unsure, rows


def site_of(u): return '.'.join((urlsplit(u).hostname or '').split('.')[-2:])
def same_site(a, b): return site_of(a) == site_of(b)


class Gone(Exception):
    """The site answered, but not with the page."""
    def __init__(self, code): super().__init__(f'answered {code}'); self.code = code


def fetch(url, most=MAX_PAGE, limit=25):
    """curl, because its time limit covers the whole visit. Some sites hold a connection open for ever."""
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'page')
        r = subprocess.run(['curl', '-sSL', '--compressed', '--proto', '=http,https', '--proto-redir', '=http,https', '--max-redirs', '6', '-m', str(limit), '--max-filesize', str(most), '-A', AGENT, '-o', f, '-w', '%{http_code} %{url_effective}', '--', url],
            capture_output=True, text=True, timeout=limit + 10)
        code, _, final = r.stdout.partition(' ')
        if r.returncode: raise OSError((r.stderr.strip() or 'failed')[:110])
        if code != '200': raise Gone(int(code or 0))
        return open(f, 'rb').read(), final


def allowed(url):
    u = urlsplit(url); rules = RobotFileParser()
    try: rules.parse(fetch(f'{u.scheme}://{u.netloc}/robots.txt', 500_000)[0].decode('utf-8', 'ignore').splitlines())
    except Gone as e: return e.code in (404, 410)
    return rules.can_fetch(AGENT, url)


def opens(url):
    """False only when the page is clearly gone. Many timing sites turn away anything but a browser."""
    try: fetch(url, 30_000_000, 15); return True
    except Gone as e: return e.code not in (404, 410) and e.code < 500
    except Exception: return False


def pages_for(meets, every):
    """Each host's schedule page, and any meet pages it has that aren't files, with the meets it holds."""
    out, extra = {}, {}
    for m in every:
        i = m.get('info')
        if i and same_site(i, m['site']) and not re.search(r'\.pdf$', i, re.I): extra.setdefault(site_of(i), set()).add(i)
    for m in meets:
        if urlsplit(m['site']).hostname is None or on(urlsplit(m['site']).hostname, NOT_HOSTS): continue
        s = m['site'].rstrip('/'); s = s if s.endswith('/schedule') or not re.search(r'/sports?/', s) else s + '/schedule'
        out.setdefault(s, []).append(m)
        for i in sorted(extra.get(site_of(s), ())): out.setdefault(i, []).append(m)
    return out


def not_old(found, starts, today, early):
    """Without results files that were already there before the meet began. Those are from another year."""
    for f in found:
        if f['kind'] == 'results' and re.search(r'\.(pdf|docx?|html?)$', urlsplit(f['url']).path, re.I) and today < starts[f['meet']]: early[f['url']] = f['meet']
    return [f for f in found if f['url'] not in early]


def due(meets, last, now):
    if not last: return True
    today = now.date(); near = any(date.fromisoformat(m['start']) - timedelta(days=2) <= today <= date.fromisoformat(m['end']) + timedelta(days=2) for m in meets)
    return now - datetime.fromisoformat(last) >= timedelta(hours=2.8 if near else 23)


def often(last, soon, links, now):
    """Timers every six hours, or every three when a meet within two days still has no results link."""
    if not last: return True
    edge = (now.date() + timedelta(days=2)).isoformat(); waiting = any(m['start'] <= edge and (not m['results'] or m.get('timer')) and 'results' not in links.get(m['id'], {}) for m in soon)
    return now - datetime.fromisoformat(last) >= timedelta(hours=2.8 if waiting else 5.8)


def combine(state, meets, approved=()):
    """One link of each kind per meet. The host's own page wins, then the timer's; otherwise the link most schools give."""
    by, out, check = {m['id']: m for m in meets}, {}, []
    votes = {}
    for page, p in state['pages'].items():
        for f in p.get('sure', []):
            if f['meet'] not in by: continue
            own = same_site(page, by[f['meet']]['site'])
            rank = 2 if own else 1 if p.get('timer') else 0
            # A visiting school's guide or results file is only about its own team.
            if rank or f['kind'] != 'info' and not same_site(f['url'], page): votes.setdefault((f['meet'], f['kind']), []).append((rank, f))
        for f in p.get('unsure', []):
            if f['meet'] not in by: continue
            if [f['meet'], f['url']] in approved: votes.setdefault((f['meet'], f['kind']), []).append((1, f))
            else: check.append(dict(f, page=page))
    for (mid, k), v in sorted(votes.items()):
        top = max(rank for rank, _ in v); best = [f for rank, f in v if rank == top]; url, n = Counter(f['url'] for f in best).most_common(1)[0]
        others = {f['url'] for f in best} - {url}
        f = next(f for f in best if f['url'] == url)
        if others and k == 'results' and n <= max(sum(x['url'] == o for x in best) for o in others):
            check.append(dict(f, row='Several different links: ' + ', '.join(sorted(others))[:300])); continue
        out.setdefault(mid, {})[k] = dict(url=url, own=top == 2, **({'name': f['name']} if 'name' in f else {}))
    return out, check


def add_meets(auto, listed, added, ours, today, now):
    """Puts confirmed new meets from timers' lists in `added`, and the rest in its `unsure` for a person."""
    for page, rows in listed.items():
        known = {m['id']: m for m in added['meets']}; found, ask, fresh = [], [], []
        for m, why in rows:
            if why:
                url = m.get('url') or m['results']
                if not any(auto.same_meet(dict(m, end=m.get('end', m['start'])), x) for x in ours): ask.append(dict(url=url, name=m['name'], start=m['start'], why=why, page=page))
                continue
            twins = [(auto.same_meet(m, x), x['name']) for x in [*ours, *(x for x in added['meets'] if x['page'] != page)]]
            if any(t for t, _ in twins): continue
            maybe = [n for t, n in twins if t is None]
            if maybe: ask.append(dict(url=m['results'], name=m['name'], start=m['start'], why='it may be the same as ' + maybe[0], page=page)); continue
            if m['id'] in known: found.append(dict(m, page=page, at=known[m['id']]['at']))
            else: fresh.append(m)
        # A flood of new meets on a page that was quiet before means its layout changed.
        if len(fresh) > 60: ask += [dict(url=m['results'], name=m['name'], start=m['start'], why='too many at once', page=page) for m in fresh]; fresh = []
        for m in fresh:
            time.sleep(1)
            if opens(m['results']): found.append(dict(m, page=page, at=now.isoformat()))
        added['meets'] = [m for m in added['meets'] if m['page'] != page] + auto.renew(added['meets'], page, found, today); added['unsure'] = [x for x in added['unsure'] if x['page'] != page] + ask
    added['meets'].sort(key=lambda m: (m['start'], m['id'])); added['unsure'].sort(key=lambda m: (m['start'], m['url']))


def main():
    load = lambda n, d: json.load(open(os.path.join(DATA, n), encoding='utf-8')) if os.path.exists(os.path.join(DATA, n)) else d
    def save(n, d):
        f = os.path.join(DATA, n)
        with open(f + '.tmp', 'w', encoding='utf-8') as o: json.dump(d, o, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(f + '.tmp', f)
    schedule = load('schedule.json', None) or sys.exit('data/schedule.json is missing.'); state = load('links_state.json', dict(pages={}, opened={})); now = datetime.now(timezone.utc).replace(microsecond=0); today = now.date()
    meets = [m for m in schedule['meets'] if m['category'] in ('NCAA', 'Conferences') and date.fromisoformat(m['end']) >= today - timedelta(days=3)]
    every = [m for m in schedule['meets'] if date.fromisoformat(m['end']) >= today - timedelta(days=3)]   # timers also do pro and road races
    soon = [m for m in meets if date.fromisoformat(m['start']) <= today + timedelta(days=AHEAD)]
    hosts = pages_for(soon, meets); todo = sorted((u for u in hosts if '--all' in sys.argv or due(hosts[u], state['pages'].get(u, {}).get('at'), now)), key=lambda u: (state['pages'].get(u, {}).get('at', ''), u))[:10**6 if '--all' in sys.argv else PER_RUN]
    lists = [u for u in TIMERS if '--all' in sys.argv or often(state['pages'].get(u, {}).get('at'), soon, load('links.json', {}).get('links', {}), now)]; todo += [u for u in lists if u not in todo]
    import auto   # here, because it uses this file
    places, listed, added = load('places.json', {}), {}, load('added.json', dict(meets=[], unsure=[]))
    def visit(u):
        try:
            if not allowed(u): return u, None, 'robots.txt says no'
            if u not in TIMERS: body, final = fetch(u); return u, (read(body, final, meets), len(body)), None
            body, final = fetch(u, 6_000_000); listed[u] = auto.pick([x for row in auto.timer_rows(body, final, TIMERS[u]) if (x := auto.meet_of(*row, places, today, final))])
            return u, (read(body, final, every, TIMERS[u]), len(body)), None
        except Exception as e: return u, None, str(e)[:120]
    # Different schools at the same time, but never two requests to one school at once.
    by_host = {}
    for u in todo: by_host.setdefault(urlsplit(u).hostname, []).append(u)
    def school(us):
        out = []
        for n, u in enumerate(us): time.sleep((10 if u in TIMERS else 2) if n else 0); out.append(visit(u))
        return out
    trouble = []; starts = {m['id']: m['start'] for m in schedule['meets']}; early = state.setdefault('early', {})
    for u in [u for u, mid in early.items() if mid not in {m['id'] for m in every}]: del early[u]
    with ThreadPoolExecutor(4) as pool:
        for u, got, why in (x for r in pool.map(school, by_host.values()) for x in r):
            p = state['pages'].setdefault(u, {}); p['at'] = now.isoformat()
            if not got: p['problem'] = why; trouble.append((u, why)); continue
            (sure, unsure, rows), _ = got; p.pop('problem', None)
            if u in TIMERS: p['timer'] = True   # already checked for the year
            else: sure, unsure = not_old(sure, starts, today.isoformat(), early), not_old(unsure, starts, today.isoformat(), early)
            # A page that suddenly lists nothing has probably changed its layout, so keep what it said before.
            if rows or not p.get('sure'): p['sure'] = sorted({json.dumps(f, sort_keys=True): f for f in sure}.values(), key=lambda f: json.dumps(f, sort_keys=True)); p['unsure'] = list({json.dumps(f, sort_keys=True): f for f in unsure}.values())
    known = {m['id'] for m in every}
    for u in list(state['pages']):
        p = state['pages'][u]
        for k in ('sure', 'unsure'): p[k] = [f for f in p.get(k, []) if f['meet'] in known]
        if now - datetime.fromisoformat(p['at']) > timedelta(days=60): del state['pages'][u]
    links, check = combine(state, every, load('links_ok.json', []))   # links_ok.json: unsure ones a person has looked at
    old = load('links.json', {}); opened = state['opened']
    fix = lambda url: re.sub(r'^http:', 'https:', url)
    fresh = sorted({fix(x['url']) for v in links.values() for x in v.values()} - set(opened))
    with ThreadPoolExecutor(4) as pool:
        for url, ok in zip(fresh, pool.map(opens, fresh)):
            if ok: opened[url] = now.isoformat()   # try a dead one again next time
    for mid in list(links):
        for k in list(links[mid]):
            url = links[mid][k]['url']; safe = fix(url)
            if safe in opened: links[mid][k]['url'] = safe
            else: check.append(dict(meet=mid, kind=k, url=url, row='The link does not open securely.')); del links[mid][k]
        if not links[mid]: del links[mid]
    # Finished meets keep the links they had.
    ends = {m['id']: m['end'] for m in schedule['meets']}
    for mid, v in old.get('links', {}).items():
        if mid not in known and mid in ends: links[mid] = v
    used = {x['url'] for v in links.values() for x in v.values()}; state['opened'] = {u: t for u, t in opened.items() if u in used}
    if links != old.get('links'): save('links.json', dict(made=now.strftime('%Y-%m-%dT%H:%M:%SZ'), links=links))
    had = json.dumps([added['meets'], added['unsure']]); add_meets(auto, listed, added, schedule['meets'], today, now)
    if json.dumps([added['meets'], added['unsure']]) != had: added['made'] = now.strftime('%Y-%m-%dT%H:%M:%SZ'); save('added.json', added)
    save('links_check.json', check); save('links_state.json', state)
    report = [f'{len(todo)} of {len(hosts) + len(TIMERS)} pages opened, {sum(len(v) for v in links.values())} links for {len(links)} meets, {len(check)} to check by hand, {len(trouble)} pages not read']
    report += [f'- could not read {u}: {w}' for u, w in trouble] + [f"- check {f['meet']} {f['kind']}: {f['url']} ({f['row'][:120]})" for f in check[:40]]
    print('\n'.join(report))
    if os.environ.get('GITHUB_STEP_SUMMARY'): open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('\n'.join(report) + '\n')


if __name__ == '__main__': main()
