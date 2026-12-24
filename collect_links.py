"""Looks on schools' own schedule pages for live results, streams and meet guides, and writes data/links.json.

Only the links are kept. A link counts when the page's own row for it has the meet's date and its name.
Anything less certain goes in `check` for a person to look at, never to phones: a wrong link is worse than none.
Pages are opened one at a time, once a day, or every three hours around a meet, and robots.txt is followed."""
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


def read(body, base, meets):
    """Links for the given meets on one page: (sure, unsure, rows), the last being meets the page lists at all."""
    doc = html.fromstring(body, parser=html.HTMLParser(encoding='utf-8')); sure, unsure, rows = [], [], set(); cache = {}
    for e in doc.xpath('//script|//style|//noscript'): e.drop_tree()
    def text(e):
        if e not in cache: cache[e] = re.sub(r'\s+', ' ', ' '.join([*e.itertext(), *(x for x in (e.get('aria-label'), e.get('title')) if x)])).strip()
        return cache[e]
    def match(t):
        got = words(t); out = []
        for m in meets:
            days = dates(t, int(m['start'][:4]))
            # One date outside the meet means the text covers more than this meet.
            if days and all(m['start'] <= d <= m['end'] for d in days):
                f = fits(m, got, same_site(m['site'], base))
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
        if not k and RESULTS.search(label) is None and not WATCH.search(label): continue
        e, hit = a, None
        for _ in range(9):
            t = text(e)
            if len(t) > 1500: break
            if WHEN.search(t):
                hit = match(t)
                if hit[1] or len(dates(t, 2000)) > 3: break
            e = e.getparent()
            if e is None: break
        if not hit or not hit[1]: continue
        rows.update(m['id'] for m in hit[1])
        if not k: continue
        found = [dict(meet=m['id'], kind=k[0], url=url, **({'name': k[1]} if k[1] else {})) for m in hit[1]]
        (sure if hit[0] == 'yes' and len(found) == 1 else unsure).extend(dict(f, **({} if hit[0] == 'yes' and len(found) == 1 else {'row': text(e)[:200]})) for f in found)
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


def combine(state, meets):
    """One link of each kind per meet. The host's own page wins; otherwise the link most schools give."""
    by, out, check = {m['id']: m for m in meets}, {}, []
    votes = {}
    for page, p in state['pages'].items():
        for f in p.get('sure', []):
            if f['meet'] not in by: continue
            own = same_site(page, by[f['meet']]['site'])
            # A visiting school's guide or results file is only about its own team.
            if own or f['kind'] != 'info' and not same_site(f['url'], page): votes.setdefault((f['meet'], f['kind']), []).append((own, f))
        check += [dict(f, page=page) for f in p.get('unsure', []) if f['meet'] in by]
    for (mid, k), v in sorted(votes.items()):
        best = [f for own, f in v if own] or [f for _, f in v]; url, n = Counter(f['url'] for f in best).most_common(1)[0]
        others = {f['url'] for f in best} - {url}
        f = next(f for f in best if f['url'] == url)
        if others and k == 'results' and n <= max(sum(x['url'] == o for x in best) for o in others):
            check.append(dict(f, row='Several different links: ' + ', '.join(sorted(others))[:300])); continue
        out.setdefault(mid, {})[k] = dict(url=url, own=any(own for own, _ in v), **({'name': f['name']} if 'name' in f else {}))
    return out, check


def main():
    load = lambda n, d: json.load(open(os.path.join(DATA, n), encoding='utf-8')) if os.path.exists(os.path.join(DATA, n)) else d
    def save(n, d):
        f = os.path.join(DATA, n)
        with open(f + '.tmp', 'w', encoding='utf-8') as o: json.dump(d, o, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(f + '.tmp', f)
    schedule = load('schedule.json', None) or sys.exit('data/schedule.json is missing.'); state = load('links_state.json', dict(pages={}, opened={})); now = datetime.now(timezone.utc).replace(microsecond=0); today = now.date()
    meets = [m for m in schedule['meets'] if m['category'] in ('NCAA', 'Conferences', 'D2 & D3') and date.fromisoformat(m['end']) >= today - timedelta(days=3)]
    soon = [m for m in meets if date.fromisoformat(m['start']) <= today + timedelta(days=AHEAD)]
    hosts = pages_for(soon, meets); todo = sorted((u for u in hosts if '--all' in sys.argv or due(hosts[u], state['pages'].get(u, {}).get('at'), now)), key=lambda u: (state['pages'].get(u, {}).get('at', ''), u))[:10**6 if '--all' in sys.argv else PER_RUN]
    def visit(u):
        try:
            if not allowed(u): return u, None, 'robots.txt says no'
            body, final = fetch(u); return u, (read(body, final, meets), len(body)), None
        except Exception as e: return u, None, str(e)[:120]
    # Different schools at the same time, but never two requests to one school at once.
    by_host = {}
    for u in todo: by_host.setdefault(urlsplit(u).hostname, []).append(u)
    def school(us):
        out = []
        for u in us: out.append(visit(u)); time.sleep(2)
        return out
    trouble = []; starts = {m['id']: m['start'] for m in schedule['meets']}; early = state.setdefault('early', {})
    for u in [u for u, mid in early.items() if mid not in {m['id'] for m in meets}]: del early[u]
    with ThreadPoolExecutor(4) as pool:
        for u, got, why in (x for r in pool.map(school, by_host.values()) for x in r):
            p = state['pages'].setdefault(u, {}); p['at'] = now.isoformat()
            if not got: p['problem'] = why; trouble.append((u, why)); continue
            (sure, unsure, rows), _ = got; p.pop('problem', None)
            sure, unsure = not_old(sure, starts, today.isoformat(), early), not_old(unsure, starts, today.isoformat(), early)
            # A page that suddenly lists nothing has probably changed its layout, so keep what it said before.
            if rows or not p.get('sure'): p['sure'] = sorted({json.dumps(f, sort_keys=True): f for f in sure}.values(), key=lambda f: json.dumps(f, sort_keys=True)); p['unsure'] = list({json.dumps(f, sort_keys=True): f for f in unsure}.values())
    known = {m['id'] for m in meets}
    for u in list(state['pages']):
        p = state['pages'][u]
        for k in ('sure', 'unsure'): p[k] = [f for f in p.get(k, []) if f['meet'] in known]
        if now - datetime.fromisoformat(p['at']) > timedelta(days=60): del state['pages'][u]
    links, check = combine(state, meets)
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
    save('links_check.json', check); save('links_state.json', state)
    report = [f'{len(todo)} of {len(hosts)} pages opened, {sum(len(v) for v in links.values())} links for {len(links)} meets, {len(check)} to check by hand, {len(trouble)} pages not read']
    report += [f'- could not read {u}: {w}' for u, w in trouble] + [f"- check {f['meet']} {f['kind']}: {f['url']} ({f['row'][:120]})" for f in check[:40]]
    print('\n'.join(report))
    if os.environ.get('GITHUB_STEP_SUMMARY'): open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('\n'.join(report) + '\n')


if __name__ == '__main__': main()
