"""Reads race results out of Wikipedia pages. Anything that looks wrong is left out, never guessed."""
import re, unicodedata
from urllib.parse import quote
from lxml import html

MONTHS = 'January February March April May June July August September October November December'.split()
MON = {m: i + 1 for i, m in enumerate(MONTHS)}
CODE = dict(l.split('=') for l in '''Albania=ALB;Algeria=ALG;Antigua and Barbuda=ANT;Argentina=ARG;Aruba=ARU;Australia=AUS;Austria=AUT;Bahamas=BAH;Bahrain=BRN;Barbados=BAR;Belgium=BEL;Belize=BIZ;Benin=BEN;Bermuda=BER;Bolivia=BOL;Botswana=BOT;Brazil=BRA;British Virgin Islands=IVB;Bulgaria=BUL;Burkina Faso=BUR;Burundi=BDI;Cameroon=CMR;Canada=CAN;Cayman Islands=CAY;Chile=CHI;China=CHN;Chinese Taipei=TPE;Colombia=COL;Congo=CGO;Costa Rica=CRC;Croatia=CRO;Cuba=CUB;Curaçao=CUW;Cyprus=CYP;Czech Republic=CZE;Czechia=CZE;Denmark=DEN;Djibouti=DJI;Dominica=DMA;Dominican Republic=DOM;Ecuador=ECU;Egypt=EGY;El Salvador=ESA;Eritrea=ERI;Estonia=EST;Ethiopia=ETH;Finland=FIN;France=FRA;Gambia=GAM;The Gambia=GAM;Germany=GER;Ghana=GHA;Great Britain=GBR;Great Britain & N.I.=GBR;Greece=GRE;Grenada=GRN;Guatemala=GUA;Guyana=GUY;Haiti=HAI;Honduras=HON;Hong Kong=HKG;Hungary=HUN;Iceland=ISL;India=IND;Iran=IRI;Ireland=IRL;Israel=ISR;Italy=ITA;Ivory Coast=CIV;Jamaica=JAM;Japan=JPN;Kazakhstan=KAZ;Kenya=KEN;Kyrgyzstan=KGZ;Latvia=LAT;Lebanon=LBN;Lesotho=LES;Liberia=LBR;Lithuania=LTU;Luxembourg=LUX;Malaysia=MAS;Mali=MLI;Mexico=MEX;Moldova=MDA;Mongolia=MGL;Morocco=MAR;Namibia=NAM;Netherlands=NED;New Zealand=NZL;Nigeria=NGR;North Korea=PRK;Norway=NOR;Pakistan=PAK;Panama=PAN;Paraguay=PAR;Peru=PER;Philippines=PHI;Poland=POL;Portugal=POR;Puerto Rico=PUR;Qatar=QAT;Romania=ROU;Rwanda=RWA;Saint Kitts and Nevis=SKN;Saint Lucia=LCA;Saint Vincent and the Grenadines=VIN;Senegal=SEN;Serbia=SRB;Sierra Leone=SLE;Singapore=SGP;Slovakia=SVK;Slovenia=SLO;South Africa=RSA;South Korea=KOR;South Sudan=SSD;Spain=ESP;Sudan=SUD;Sweden=SWE;Switzerland=SUI;Tanzania=TAN;Thailand=THA;Togo=TOG;Trinidad and Tobago=TTO;Tunisia=TUN;Turkey=TUR;Türkiye=TUR;Turks and Caicos Islands=TKS;U.S. Virgin Islands=ISV;Uganda=UGA;Ukraine=UKR;United Kingdom=GBR;United States=USA;Uruguay=URU;Uzbekistan=UZB;Venezuela=VEN;Zambia=ZAM;Zimbabwe=ZIM;Athlete Refugee Team=ART;Refugee Olympic Team=EOR;Oman=OMA;Saudi Arabia=KSA;United Arab Emirates=UAE;Sri Lanka=SRI;Macau=MAC;Maldives=MDV;Palestine=PLE;Kuwait=KUW;Indonesia=INA;Timor-Leste=TLS;Laos=LAO;Vietnam=VIE;Nepal=NEP;Fiji=FIJ;Yemen=YEM;Turkmenistan=TKM;Tajikistan=TJK;Bhutan=BHU;Cambodia=CAM;Jordan=JOR;Papua New Guinea=PNG;Seychelles=SEY;Niger=NIG;Armenia=ARM;Azerbaijan=AZE;Georgia=GEO;Bangladesh=BAN;Iraq=IRQ;Syria=SYR;Myanmar=MYA;Brunei=BRU;Mauritius=MRI;Malawi=MAW;Mozambique=MOZ;Madagascar=MAD;Angola=ANG;Chad=CHA;Gabon=GAB;Guinea=GUI;Somalia=SOM;Eswatini=SWZ;Libya=LBA;Mauritania=MTN;Democratic Republic of the Congo=COD;Montenegro=MNE;North Macedonia=MKD;Bosnia and Herzegovina=BIH;Kosovo=KOS;Belarus=BLR;Malta=MLT;Andorra=AND;San Marino=SMR;Monaco=MON;Gibraltar=GIB'''.split(';'))
NATIONS = set(CODE) | {'England', 'Scotland', 'Wales'}
EV = [(' mile', 'Mile'), ('10,000 metres', '10,000m'), ('5000 metres', '5000m'), ('3000 metres steeplechase', '3000m steeplechase'), ('3000 metres', '3000m'), ('1500 metres', '1500m'), ('800 metres', '800m'), ('400 metres hurdles', '400m hurdles'), ('400 metres', '400m'), ('200 metres', '200m'), ('110 metres hurdles', '110m hurdles'), ('100 metres hurdles', '100m hurdles'), ('100 metres', '100m'), ('60 metres hurdles', '60m hurdles'), ('60 metres', '60m'), ('marathon', 'Marathon')]
CHAMP = re.compile(r"(Summer Olympics|World Athletics (?:Indoor |Ultimate )?Championships?|European Athletics (?:Indoor )?Championships|Commonwealth Games|Asian Games|African Championships in Athletics) – (Men|Women)'s (.+)$")
MARATHON = re.compile(r'^20\d\d (Boston|London|New York City|Chicago|Berlin|Tokyo|Sydney) Marathon$')
DIAMOND = {'Bislett Games': 'Oslo', 'Herculis': 'Monaco', 'Weltklasse Zürich': 'Zurich', 'London Athletics Meet': 'London', 'Memorial Van Damme': 'Brussels', 'Golden Gala': 'Rome', 'Bauhausgalan': 'Stockholm', 'Bauhaus-galan': 'Stockholm', 'BAUHAUS-galan': 'Stockholm', 'Meeting de Paris': 'Paris', 'Athletissima': 'Lausanne', 'Kamila Skolimowska Memorial': 'Silesia', "Meeting International Mohammed VI d'Athlétisme de Rabat": 'Rabat'}


def text(e):
    parts = []
    def walk(n):
        if not isinstance(n.tag, str) or n.tag in ('sup', 'style', 'script') or 'mw-editsection' in (n.get('class') or ''): return
        parts.append(n.text or '')
        for c in n: walk(c); parts.append(c.tail or '')
    walk(e)
    return re.sub(r'\s+', ' ', ''.join(parts).replace('\xa0', ' ')).strip()


def mark(s):
    s = re.sub(r'\[.*?\]|\(.*?\)', '', s).strip(); m = re.match(r'(?:0(?=\d:\d\d:))?(\d+(?::\d\d)*(?:[.:]\d+)?)', s)
    if m: return re.sub(r'^0(?=\d:)', '', m[1])
    m = re.search(r'DNF|DNS|DQ|DSQ', s)
    return m[0].replace('DSQ', 'DQ') if m else None


def seconds(t):
    v = 0
    for x in t.split(':'): v = v * 60 + float(x)
    return v


def metres(e):
    e = e.replace(',', '')
    if 'arathon' in e: return 21097 if 'Half' in e else 42195
    if 'ile' in e: return 1609
    m = re.match(r'(\d+) ?(K|m)', e)
    return int(m[1]) * (1000 if m[2] == 'K' else 1)


def athlete_id(n):
    n = ''.join(c for c in unicodedata.normalize('NFD', n) if not unicodedata.category(c).startswith('M'))
    return 'a-' + re.sub(r'[\W_]+', '-', re.sub(r"[’']", '', n).lower()).strip('-')


def rank_of(cell):
    img = cell.xpath('.//img/@alt')
    m = re.match(r'(\d+)', img[0]) if img else None
    return m[1] if m else '' if img else text(cell)


def person(cell):
    """Name and the page it links to, if any."""
    a = next((a for a in cell.xpath('.//a[@title and not(contains(@class,"mw-file"))]') if a.text_content().strip() and not re.search(r' at the | in ', a.get('title')) and a.text_content().strip() not in NATIONS), None)
    name = re.sub(r'\s*\(.*?\)', '', text(a) if a is not None else text(cell)).strip()
    for x in NATIONS:
        if name.endswith(' ' + x) and ' ' in name[:-len(x) - 1]: name = name[:-len(x) - 1].strip()
    return name, a.get('title') if a is not None and 'redlink' not in a.get('href', '') else None


ATHLETE = ('athlete', 'name', 'runner', 'athletes')
def table(t):
    """Rows of a results table: [name, page, nation, rank, time]."""
    hdr = None; out = []
    for r in t.xpath('./tbody/tr|./tr'):
        c = r.xpath('./td|./th')
        if hdr is None:
            h = [text(x).lower() for x in c]
            if any(x in ATHLETE for x in h) and any(x.split(' ')[0] in ('time', 'result', 'mark') for x in h): hdr = h
            continue
        if len(c) < len(hdr) - 3 or not r.xpath('./td'): continue
        ai = next(i for i, x in enumerate(hdr) if x in ATHLETE); ti = next(i for i, x in enumerate(hdr) if x.split(' ')[0] in ('time', 'result', 'mark'))
        if len(c) <= max(ai, ti): continue
        ni = next((i for i, x in enumerate(hdr) if x in ('nation', 'nationality', 'country', 'noc')), None)
        nat = text(c[ni]) if ni is not None and ni < len(c) else (re.search(r'\((\w{3})\)', text(c[ai])) or [None, ''])[1]
        if not nat: nat = next((x for x in c[ai].xpath('.//img/@alt|.//img/../../@title|.//a[.//img]/@title') if x), '')
        out.append([*person(c[ai]), nat, rank_of(c[0]), text(c[ti])])
    return out


def event(s):
    s = re.sub(r'\(.*', '', re.sub(r'\[\d+\]', '', s)).lower(); s = re.sub(r'\b5 ?(?:kilomet(?:re|er)s?|km)\b', '5k', s).replace('metres', 'm').replace('meters', 'm').replace('meter', 'm').replace('-', ' '); s = re.sub(r"(wo)?men's|(wo)?men\b|final|results", '', s).strip()
    if re.search(r'relay|walk|jump|vault|put|throw|athlon|team|mixed|wheel|para|ambul|t\d\d', s): return
    s = re.sub(r'(\d) m\b', r'\1m', re.sub(r'\s+', ' ', s)).replace('10000m', '10,000m').replace('5k', '5K').replace('half marathon', 'Half marathon')
    if s in ('mile', 'road mile'): return 'Road mile' if 'road' in s else 'Mile'
    return s if re.fullmatch(r'(60|100|110|200|400|800|1500|3000|5000|10,000)m( hurdles| steeplechase)?|5K|Half marathon', s) else None


def info_date(doc, year):
    """Last day of the meet, and the whole range when it's more than one day."""
    s = ' '.join(' '.join(e.xpath('./td')[0].itertext()) for e in doc.xpath('//table[contains(@class,"infobox")]//tr') if e.xpath('./th') and e.xpath('./td') and text(e.xpath('./th')[0]).startswith('Date'))
    s = re.sub(r'[–—-]', '-', re.sub(r'\s+', ' ', s)); M = '|'.join(MONTHS)
    q = re.search(rf'({M}) (\d{{1,2}}) ?- ?({M})? ?(\d{{1,2}})\b', s)
    if q: a = (q[1], q[2], q[3] or q[1], q[4])
    elif q := re.search(rf'(\d+) ?({M})? ?- ?(\d+) ({M})', s): a = (q[2] or q[4], q[1], q[4], q[3])
    elif q := re.search(rf'({M}) (\d{{1,2}})\b', s): a = (q[1], q[2], q[1], q[2])
    elif q := re.search(rf'\b(\d{{1,2}}) ({M})\b', s): a = (q[2], q[1], q[2], q[1])
    else: return None, None
    end = f'{year}-{MON[a[2]]:02d}-{int(a[3]):02d}'
    return end, None if a[:2] == a[2:] else f"{a[0][:3]} {a[1]}–{'' if a[0] == a[2] else a[2][:3] + ' '}{a[3]}, {year}"


def final_date(info, year):
    M = '|'.join(MONTHS); i = info[info.find('Date'):] if 'Date' in info else ''
    seg = re.split(r'Compet|Winning|Website|Champions|Total', i)[0]
    ds = re.findall(r'(\d{1,2}) (%s)(?: \d{4})?\s*(\([^)]*\))?' % M, seg)
    if ds:
        f = [d for d in ds if 'final' in re.sub('semi-finals?', '', d[2])] or ds
        return '%s-%02d-%02d' % (year, MON[f[-1][1]], int(f[-1][0]))
    m = re.findall(r'(%s) (\d{1,2})(?:, \d{4})?\b' % M, seg)
    return '%s-%02d-%02d' % (year, MON[m[-1][0]], int(m[-1][1])) if m else None


def round_of(p):
    p = p.lower()
    if 'semi' in p: return 'Semifinal'
    if 'prelim' in p: return 'Preliminary'
    if 'repech' in p or 'repêch' in p: return 'Repechage'
    if 'quarter' in p: return 'Quarterfinal'
    if re.search(r'heat|round 1|first round|round one', p): return 'Heat'


def champ_name(t):
    if 'Olympics' in t: return re.search(r'20\d\d', t)[0] + ' Olympics'
    if 'Commonwealth' in t: return 'Commonwealth Games'
    if 'Asian Games' in t: return 'Asian Games'
    if 'African' in t: return 'African Championships'
    if 'European' in t: return 'European Indoor Championships' if 'Indoor' in t else 'European Championships'
    return 'World Indoor Championships' if 'Indoor' in t else 'World Ultimate Championship' if 'Ultimate' in t else 'World Championships'


def meet_name(n):
    if n in DIAMOND: return DIAMOND[n] + ' Diamond League'
    if 'Trials' in n: return 'US Olympic Trials'
    return re.sub(r' Track and Field Championships', ' Championships', n).replace('NCAA Division I ', 'NCAA ').replace('World Athletics Road', 'World Road').replace(' Track season', '')


def read(title, page, names, log=lambda *a: None):
    """Finals and earlier rounds on one page. `names` maps page titles to the names SplitLine uses."""
    doc = html.fromstring(page); year = re.search(r'20\d\d', title)[0]; url = 'https://en.wikipedia.org/wiki/' + quote(title.replace(' ', '_'), safe="/_(),'")
    races, rounds = [], []

    def finish(meet, day, dates, div, ev, rows, need_nation, cap):
        out = []; seen = set()
        for n, link, nat, rk, t in rows:
            n = names.get(link) or n; m = mark(t); code = CODE.get(nat, '')
            if not n or not m or not re.search(r'\S \S', n) or re.search(r'\d', n) or (need_nation and not code): continue
            timed = m[0].isdigit(); r = re.match(r'\d+', rk or ''); pl = int(r[0]) if r and timed else None
            if timed and pl is None:
                if not (rk or '').strip() and out and out[-1][2]: pl = out[-1][2] + (1 if need_nation else 0)
                else: continue
            if athlete_id(n) in seen: continue
            seen.add(athlete_id(n)); out.append([n, code, pl, m])
        out = out[:cap]; done = [x for x in out if x[2]]; why = None
        if len(out) < 3 or len(done) < 3 or out[0][2] != 1: why = 'no clear winner'
        elif any(b[2] < a[2] for a, b in zip(done, done[1:])): why = 'places out of order'
        else:
            try: ts = [seconds(x[3]) for x in done]
            except ValueError: ts = None
            d = metres(ev)
            if ts is None: why = 'unreadable time'
            elif any(b < a for a, b in zip(ts, ts[1:])): why = 'times out of order'
            elif any(not (3 < d / t < 12.6 and (d < 800 or d / t < 8.2)) for t in ts): why = 'impossible time'
            elif not day: why = 'no date'
        if why: log(title, div, ev, why); return
        races.append(dict(id=re.sub(r'\W+', '-', f'{meet} {year} {div} {ev}'.lower()), meet=f'{meet} {year}', date=day, event=ev, division=div, url=url, rows=out, **({'dates': dates} if dates else {})))

    q = CHAMP.search(title); info = ' '.join(text(x) for x in doc.xpath('//table[contains(@class,"infobox")]')[:1])[:700]
    if q or MARATHON.match(title):
        found = []; h = {2: '', 3: '', 4: '', 5: ''}
        for e in doc.iter('h2', 'h3', 'h4', 'h5', 'table'):
            if e.tag != 'table':
                l = int(e.tag[1]); h[l] = text(e); [h.__setitem__(k, '') for k in h if k > l]; continue
            if 'wikitable' not in (e.get('class') or ''): continue
            rows = table(e)
            if rows: found.append((dict(h), ' '.join(h.values()) + ' ' + ' '.join(text(x) for x in e.xpath('./caption')), rows))
        if q:
            ev = next((b for a, b in EV if title.endswith(a)), None)
            if not ev or not found: return races, rounds
            heads = [x[0] for x in found]; last = found[-1]
            # While a championship is under way, the last table on the page may only be a heat.
            is_final = lambda h: not any(round_of(h[k]) for k in (3, 4, 5)) or h[3].lower().strip() in ('final', 'finals')
            if is_final(last[0]): finish(champ_name(title), final_date(info, year), None, q[2], ev, last[2], True, 40 if ev == 'Marathon' else 99)
            for h_, _, rows in found:
                if ev == 'Marathon' or is_final(h_): continue
                lb = None
                for part in (h_[3], h_[4], h_[5]):
                    lb = round_of(part)
                    if lb and not (lb == 'Heat' and re.match(r'heat \d', part.lower()) and round_of(h_[3])): break
                if not lb: continue
                for n, link, nat, rk, t in rows:
                    n = names.get(link) or n; m = mark(t); r = re.match(r'\d+', rk or '')
                    if not m or not m[0].isdigit() or not r or not re.search(r'\S \S', n) or nat not in CODE: continue
                    try: v = metres(ev) / seconds(m)
                    except (ValueError, ZeroDivisionError): continue
                    if 3 < v < 12.6: rounds.append([n, CODE[nat], q[2], f"{year}|{'Olympic Games' if 'Olympics' in title else champ_name(title)}|{ev}|{r[0]}|{lb}|{m}"])
        else:
            for div, rx in (('Men', r"\bmen\b|\bmen's\b"), ('Women', r"\bwomen\b|\bwomen's\b")):
                c = [r for _, k, r in found if re.search(rx, k, re.I) and not re.search('wheel|handcyc|cycle|para', k, re.I)]
                if c: finish(title[5:], final_date(info, year), None, div, 'Marathon', c[0], True, 40)
        return races, rounds

    meet = meet_name(re.sub(r'^20\d\d ', '', title)); day, dates = info_date(doc, year); h = {2: '', 3: '', 4: ''}; seen = set()
    for e in doc.iter('h2', 'h3', 'h4', 'table'):
        if e.tag != 'table':
            l = int(e.tag[1]); h[l] = text(e); [h.__setitem__(k, '') for k in h if k > l]; continue
        if 'wikitable' not in (e.get('class') or ''): continue
        cap = ' '.join(text(x) for x in e.xpath('./caption')); path = ' '.join(h.values()) + ' ' + cap; div = 'Women' if re.search('women', path, re.I) else 'Men' if re.search(r'\bmen', path, re.I) else None
        rs = e.xpath('./tbody/tr'); hd = [{'place': 'rank', 'nation': 'nationality', 'country': 'nationality'}.get(text(c).lower(), text(c).lower()) for c in rs[0]] if rs else []
        # The 2023 road running page heads the names "Nation" and the countries "Country".
        if rs and [text(c).lower() for c in rs[0]][:3] == ['rank', 'nation', 'country']: hd[1] = 'athlete'
        if not div: continue
        if 'gold' in hd and ('USA' in meet or 'Trials' in meet) and 'para' not in path.lower():
            for r in rs[1:]:
                c = r.xpath('./td|./th'); ev = event(text(c[0])) if c else None
                if ev and len(c) >= 7: finish(meet, day, dates, div, ev, [[*person(c[1 + 2 * i]), 'United States', str(i + 1), text(c[2 + 2 * i])] for i in range(3)], False, 3)
        elif not re.search(r'\bnational event|heat|semi|\bB race', path, re.I) and 'rank' in hd and 'time' in hd and ('athlete' in hd or 'name' in hd):
            ev = (event(cap.replace('Wanamaker ', '').replace('Bowerman ', '').replace('Dream ', '')) if cap else None) or event(h[4] or h[3])
            if not ev or (div, ev) in seen: continue
            seen.add((div, ev)); rows = []; ni = next(i for i, x in enumerate(hd) if x in ('athlete', 'name'))
            for r in rs[1:]:
                c = r.xpath('./td|./th')
                if len(c) <= max(ni, hd.index('time')): continue
                rows.append([*person(c[ni]), text(c[hd.index('nationality')]) if 'nationality' in hd else '', rank_of(c[0]), re.sub(r'\s*\(.*', '', text(c[hd.index('time')]))])
            finish(meet, day, dates, div, 'Road mile' if 'Road' in meet and ev == 'Mile' else ev, rows, False, 20 if 'Road' in meet else 99)
    return races, rounds
