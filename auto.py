"""Meets that go into the app without a person: ones a timing company lists on its own page with a name, a date in a
known year, a place we can name, and a page that opens. Anything short of that goes on the list for a person."""
import hashlib, re
from datetime import date, timedelta
from urllib.parse import urldefrag, urljoin, urlsplit
from lxml import html
from collect_links import on, PLAIN, WHEN, dates, flat_rows, headings_of, this_year, words

STATES = dict(x.split(':') for x in 'AL:Alabama AK:Alaska AZ:Arizona AR:Arkansas CA:California CO:Colorado CT:Connecticut DE:Delaware DC:D.C. FL:Florida GA:Georgia HI:Hawaii ID:Idaho IL:Illinois IN:Indiana IA:Iowa KS:Kansas KY:Kentucky LA:Louisiana ME:Maine MD:Maryland MA:Massachusetts MI:Michigan MN:Minnesota MS:Mississippi MO:Missouri MT:Montana NE:Nebraska NV:Nevada NH:New_Hampshire NJ:New_Jersey NM:New_Mexico NY:New_York NC:North_Carolina ND:North_Dakota OH:Ohio OK:Oklahoma OR:Oregon PA:Pennsylvania RI:Rhode_Island SC:South_Carolina SD:South_Dakota TN:Tennessee TX:Texas UT:Utah VT:Vermont VA:Virginia WA:Washington WV:West_Virginia WI:Wisconsin WY:Wyoming'.split())
CITY = re.compile(r"((?:[A-Z][A-Za-z.'’]*\.? ?){1,4}),{1,2} ?([A-Z]{2})\b")
# Where a timer mostly works, for colleges that share a name.
HOME = {'wayzataresults.com': ('Minnesota', 'Iowa'), 'blacksquirreltiming.com': ('Nebraska', 'Missouri', 'Kansas', 'Iowa'), 'accuracetiming.com': ('Illinois', 'Iowa', 'Wisconsin'), 'finishedresults.com': ('California',)}
# High school, youth and league meets run into the hundreds a month and aren't what the app is for.
SCHOOL = re.compile(r'\b(hs|h\.s\.|high school|middle school|intermediate|unified|elementary|jr\.?|youth|jv|varsity|k-?8|league|mstca|frosh|novice|kids?|age group|aau|cyo|sections?|all-ages|vtfoa|district|jo|junior olympics?|turkey trot|nxr|nike)\b', re.I)
WORTH = re.compile(r"\b(university|college|univ|cal state|ucla|usc|usatf|elite|pro|collegiate|distance night|sunset tour|track fest|naia|ncaa|njcaa|niaa|3c2a)\b|\b[A-Z][a-z]+ (state|tech)\b", re.I)
TWO_YEAR = re.compile(r'\b(cc|rcc|3c2a|cccaa|njcaa|community college|city college|orange coast|orange empire|south coast conference|western state conference|citrus|junior college)\b', re.I)
LABEL = re.compile(r'^(--|view|results ?>?|live( event-by-event)? results|event-by-event results|meet ?>?|schedule.*|entries|info|pdf|upcoming|cross country|(indoor |outdoor )?track( & field)?|road race|new!?|\d{1,2}|,? ?20\d\d|(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?([–-](mon|tue|wed|thu|fri|sat|sun)[a-z]*)?|\d{1,2}[–-]\d{1,2}|(jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?)$', re.I)
BACK, AHEAD = 45, 330
# Names timers use that the list of colleges doesn't have, or has more than once.
ALSO = {'UCLA': 'Los Angeles, California', 'USC': 'Los Angeles, California', 'Wartburg College': 'Waverly, Iowa', 'University of Dubuque': 'Dubuque, Iowa', 'University of Nebraska-Kearney': 'Kearney, Nebraska',
        'University of Nevada Las Vegas': 'Las Vegas, Nevada', 'La Verne': 'La Verne, California', 'Citrus CC': 'Glendora, California', 'Riverside City College (RCC)': 'Riverside, California', 'Orange Coast College': 'Costa Mesa, California',
        'Mt. SAC': 'Walnut, California', 'Claremont-Mudd-Scripps (CMS)': 'Claremont, California', 'Pomona-Pitzer Colleges': 'Claremont, California', 'San Diego Mesa CC': 'San Diego, California', 'McNeese State University': 'Lake Charles, Louisiana', 'El Camino CC': 'Torrance, California', 'Mesa CC': 'Mesa, Arizona', 'Cal State LA': 'Los Angeles, California',
        'Westmont College': 'Santa Barbara, California', 'Soka University of America': 'Aliso Viejo, California', 'Azusa Pacific University': 'Azusa, California', 'University of Redlands': 'Redlands, California', 'Point Loma Nazarene University': 'San Diego, California', 'Cal State San Marcos': 'San Marcos, California',
        'Fresno Pacific University': 'Fresno, California', 'Sacramento State': 'Sacramento, California', 'TBA (NV)': 'Las Vegas, Nevada', 'Utah Tech': 'St. George, Utah', 'UVM': 'Burlington, Vermont'}


def timer_rows(body, base, timer):
    """(link, whole row, its pieces of text, the year in the heading above) for every meet on a timer's list."""
    doc = html.fromstring(body, parser=html.HTMLParser(encoding='utf-8'))
    for e in doc.xpath('//script|//style|//noscript|//comment()'):
        if e.getparent() is not None: e.drop_tree()
    years, flat, seen = headings_of(doc), flat_rows(doc, base, timer), set(); tidy = lambda s: re.sub(r'\s+', ' ', s).strip()
    for a in doc.iter('a'):
        url = urldefrag(urljoin(base, (a.get('href') or '').strip()))[0]
        if not re.search(timer, url) or url in seen: continue
        e = a
        for _ in range(9):
            row = tidy(' '.join(e.itertext()))
            if len(row) > 300 or WHEN.search(row) or e.getparent() is None: break
            e = e.getparent()
        if len(row) <= 300 and WHEN.search(row): bits = [tidy(x) for x in e.itertext() if x.strip()]
        elif a in flat and flat[a][1] == 1: row = flat[a][0]; bits = [row]
        else: continue
        seen.add(url); yield re.sub('^http:', 'https:', url), row, bits, years.get(a)


def secure(url, page):
    """Black Squirrel keeps its files on an address with no https, which phones refuse. Its results page has the same files."""
    return page if on(urlsplit(url).hostname, ['blacksquirrelresults.com']) else url


def city_of(text, places, home=()):
    """"City, State" from "City, ST", or from a college's name. None unless there is exactly one answer."""
    if m := CITY.search(text):
        if m[2] in STATES: return f"{m[1].strip()}, {STATES[m[2]].replace('_', ' ')}"
    t = re.sub(r'^NW ', 'Northwest ', text.strip()); t = re.sub(r'^(CSU?|Cal State)\s*,?\s+(?!Univ)', 'California State University, ', t)
    if '(' in t and (m := re.search(r',\s*([A-Za-z. ]+) \(([A-Z]{2})\)$', t)) and m[2] in STATES: return f"{m[1].strip()}, {STATES[m[2]].replace('_', ' ')}"
    for name in (text.strip(), t, *re.split(r' - |, ', text.strip())):
        if name in ALSO: return ALSO[name]
        if name == 'Drake Stadium' and 'Iowa' in home: return 'Des Moines, Iowa'
        if name == 'Concordia University' and 'Nebraska' in home: return 'Seward, Nebraska'
    for name in dict.fromkeys((t, t.replace('Saint ', 'St. '), t.replace('St. ', 'Saint '), t.replace('-', ' '), t.replace(', ', ' '), t.split(', ')[-1], re.sub(r'^.* - ', '', t))):
        got = places.get(name, [])
        if len(got) > 1: got = [c for c in got if c.split(', ')[-1] in home]
        if len(got) == 1: return got[0]
    return None


def sort_of(name, place, college=False):
    t = f'{name} {place}'
    if re.search(r'\busatf\b', t, re.I): return 'USATF'
    if TWO_YEAR.search(t) or re.search(r'\b(niaa|winter qualifier|state (track|championships|meet|finals)|regionals|all-?comers?|\d+ ?k|sunset tour|distance night)\b', name, re.I): return 'Other meets'
    if not college and not re.search(r'\b(university|college|univ|cal state|ucla|usc|state|tech)\b', place, re.I): return 'Other meets' if not re.search(r'\b(university|college|collegiate|ncaa)\b', name, re.I) else 'NCAA'
    return 'Conferences' if re.search(r'\bchampionships?\b', name, re.I) and not re.search(r'\b(qualif|dual|series)', name, re.I) else 'NCAA'


def meet_of(url, row, bits, heading, places, today, base):
    """(meet, None), (what is there, why it isn't certain), or None for a row that isn't ours to add."""
    if SCHOOL.search(row) or 'flashresults' not in base and not WORTH.search(row): return None
    span = None
    for y in (today.year - 1, today.year, today.year + 1):
        days = sorted(dates(row, y))
        if days and (today - timedelta(days=BACK)).isoformat() <= days[0] <= (today + timedelta(days=AHEAD)).isoformat() and this_year(dict(start=days[0], end=days[-1]), row, url, heading): span = days; break
    if not span or (date.fromisoformat(span[-1]) - date.fromisoformat(span[0])).days > 6: return None
    host = '.'.join(urlsplit(base).hostname.split('.')[-2:]); venue = ''
    if len(bits) == 1 and (m := re.match(r'(?:20\d\d(?:-\d\d(?:\d\d)?)?\s+)?(.+?)\s+(TRACK at New Balance|Boston University Track) - ([A-Za-z ]+) ([A-Z]{2}) - ', row)): name, venue, city = m[1], m[2], f'{m[3]}, {STATES.get(m[4], "").replace("_", " ")}'
    elif m := re.search(r'^(.+?) -- Results .*? \d+(?:-\d+)? - (.+?) - ([^-]+, [A-Z]{2})$', row): name, venue, city = m[1], m[2], city_of(m[3], places)
    else:
        # Dates, weekdays and buttons are taken out. What's left is the name, then the place.
        left = [b for b in bits if not LABEL.match(b) and not re.fullmatch(r'[\s\d,–-]*(to)?[\s\d,–-]*', re.sub(r'\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*day\b|\b20\d\d\b', '', WHEN.sub('', b), flags=re.I))]
        if 'cfpitiming.com' in url and re.search('/McNeese', url): left = ['McNeese ' + re.sub(r'\bmcneese\b|\bmeet\b', '', WHEN.sub('', row), flags=re.I).strip(' ,-'), 'McNeese State University']   # its own meets, listed without a place
        if len(left) < 2: return dict(name=row[:120], start=span[0], url=url), 'no place given'
        name, venue = left[0], left[1]; city = city_of(venue, places, HOME.get(host, ()))
        if city and CITY.fullmatch(venue): venue = ''
        elif city and (m := CITY.search(venue)): venue = venue[:m.start()].strip(' ,-')
    if venue.upper().startswith('TBA'): venue = ''
    name = re.sub(r'\s+', ' ', re.sub(r'^20\d\d(-\d\d(\d\d)?)?\s+', '', name)).strip(' -–,').replace('Asscioation', 'Association')
    meet = dict(id='auto-' + hashlib.sha256(re.sub(r'^https?://(www\.)?', '', url).encode()).hexdigest()[:10], name=name, category=sort_of(name, f'{venue} {row}' if len(bits) == 1 else venue, 'flashresults' in base), start=span[0], end=span[-1], city=city, watch=None, results=secure(url, base), site=secure(url, base), **({'venue': venue} if venue else {}))
    if not 4 <= len(name) <= 100 or not re.search(r'[A-Za-z]{3}', name) or len(venue) > 100: return dict(name=row[:120], start=span[0], url=url), 'the name is unclear'
    return meet, None if city else 'the city is not known'


DULL = PLAIN | set('track state tech usatf to friday night collegiate intercollegiate conference final finals qualifier chance south north east west coast series first last winter spring season opener women men college multis multi sprints distance vs dual'.split())


def same_meet(a, b):
    """True for one meet listed twice, None when it may be, False when it isn't."""
    if a['start'] > b['end'] or a['end'] < b['start']: return False
    x, y = ({w for w in words(m['name']) if not w.isdigit() and w not in DULL} for m in (a, b)); both = x & y
    near = plain(a.get('city')) == plain(b.get('city')) != '' or bool({w for w in words(a.get('venue') or '') if len(w) > 4 and w not in DULL} & {w for w in words(b.get('venue') or '') if len(w) > 4 and w not in DULL | {'stadium', 'center', 'complex', 'fieldhouse', 'indoor'}})
    if both and (near or len(both) > 1 or x == y): return True
    return None if near else False


def plain(s): return ' '.join(words((s or '').split(',')[0]))


def pick(rows):
    """One entry per meet when a timer lists it twice. A live page beats a PDF."""
    out = {}
    for m, why in rows:
        k = (m['name'].lower(), m['start'])
        if k not in out or out[k][0]['url' if 'url' in out[k][0] else 'results'].lower().endswith('.pdf'): out[k] = (m, why)
    return list(out.values())


def renew(old, page, found, today):
    """What one timer's page adds now. A meet it no longer lists is dropped if it hasn't happened yet, unless the page looks broken."""
    had = [m for m in old if m['page'] == page]
    if not found: return had
    now = {m['id']: m for m in found}
    return list(now.values()) + [m for m in had if m['id'] not in now and m['end'] < today.isoformat()]


EVENTS = [('3000m steeplechase', r'steeplechase|steeple'), ('60m hurdles', r'60 ?m(?:et(?:er|re)s?)? hurdles|60mh'), ('110m hurdles', r'110 ?m(?:et(?:er|re)s?)? hurdles|110mh'), ('100m hurdles', r'100 ?m(?:et(?:er|re)s?)? hurdles|100mh'), ('400m hurdles', r'400 ?m(?:et(?:er|re)s?)? hurdles|400mh'),
          ('2 miles', r'(?:2|two)[- ]miles?'), ('Mile', r'(?<!two )(?<!two-)(?<!2 )(?<!2-)(?<!half )miles?'), ('Half marathon', r'half[- ]marathon'), ('Marathon', r'(?<!half )(?<!half-)marathon'), *((e, rf'(?<![\d,.]){n}[- ]?m(?:et(?:er|re)s?)?(?! ?hurdles)') for e, n in (('60m', '60'), ('100m', '100'), ('200m', '200'), ('400m', '400'), ('800m', '800'), ('1500m', '1,?500'), ('3000m', '3,?000'), ('5000m', '5,?000'), ('10,000m', '10,?000')))]
JOINS = re.compile(r"\b(declares?|to (race|run|headline|contest|face|return|compete|star|debut|open|light up)|headlines?|leads?|set (for|to)|confirmed|joins?|will (race|run|face|headline|return|contest|compete)|returns? (to|for)|announced|enters?|vs\.?|showdown)\b", re.I)
NOT_IN = re.compile(r"\b(withdr\w+|scratch\w*|out of|injur\w*|miss(es)?|pulls? out|won't|will not|not (run|race)\w*|cancel\w*|after|wins?|won|breaks?|broke|smash\w*|defeats?|beats?|sets? (a |the )?\w* ?record|recap|results?|former|coach\w*|retire\w*|doubtful|hopes?|may|might|could|if|should|podcast|interview|remember\w*|flashback|legend|dies|statement)\b|\?", re.I)


def runners_of(title, meet, people):
    """Runners the organizer's own headline puts in one event: [(name, team, division, event)]. people is {name: [country, sex]}.
    Empty unless the headline says they're racing, names exactly one event, and nothing in it suggests otherwise."""
    body = re.sub(r"'s\b|’s\b", 's', title)
    if NOT_IN.search(body) or not JOINS.search(body): return []
    if 'marathon' in meet['name'].lower(): body = body.replace(meet['name'], '')
    events = [e for e, rx in EVENTS if re.search(rf'\b(?:{rx})\b', body, re.I)]
    if len(events) != 1: return []
    said = {'M'} if re.search(r"\bmens?\b", body, re.I) else set()
    if re.search(r"\bwomens?\b", body, re.I): said.add('W')
    flat = ' ' + ' '.join(words(title)) + ' '; got = [(n, *p) for n, p in people.items() if len(words(n)) > 1 and f" {' '.join(words(n))} " in flat]
    if not got or any(not c or sex not in ('M', 'W') or said and said != {sex} for _, c, sex in got) or len({sex for *_, sex in got}) != 1: return []
    return [(n, c, 'Men' if sex == 'M' else 'Women', events[0]) for n, c, sex in got]
