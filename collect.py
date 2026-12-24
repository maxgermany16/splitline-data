"""Looks for new results on Wikipedia and writes data/results.json. Run by .github/workflows/update.yml.

Gentle on purpose: it asks which pages changed (50 a request), then opens only those, one at a time.
A page is used once its last edit is 15 minutes old, so most vandalism is undone before we read it."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import parser as pages

HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, 'data')
SETTLE = timedelta(minutes=15); MOST = 60   # pages opened per run
TRACK = ['100 metres', '200 metres', '400 metres', '800 metres', '1500 metres', '5000 metres', '10,000 metres', '3000 metres steeplechase', '400 metres hurdles', 'marathon']
INDOOR = ['60 metres', '400 metres', '800 metres', '1500 metres', '3000 metres', '60 metres hurdles']


def titles(y):
    out = [f'{y} {c} Marathon' for c in ('Tokyo', 'Boston', 'London', 'Sydney', 'Berlin', 'Chicago', 'New York City')]
    out += [f'{y} {n}' for n in ('Doha Diamond League', 'Shanghai Diamond League', 'Xiamen Diamond League', 'Golden Gala', "Meeting International Mohammed VI d'Athlétisme de Rabat", 'Bislett Games', 'Bauhausgalan', 'BAUHAUS-galan', 'Meeting de Paris', 'Prefontaine Classic', 'Herculis', 'Athletissima', 'London Athletics Meet', 'Kamila Skolimowska Memorial', 'Memorial Van Damme', 'Weltklasse Zürich', 'Millrose Games', 'New Balance Indoor Grand Prix', 'USA Indoor Track and Field Championships', 'USA Outdoor Track and Field Championships', 'NCAA Division I Indoor Track and Field Championships', 'NCAA Division I Outdoor Track and Field Championships', 'World Athletics Road Running Championships', 'United States Olympic trials (track and field)')]
    champs = [(f'{y} World Athletics Indoor Championships', INDOOR), (f'{y} European Athletics Indoor Championships', INDOOR)]
    big = [f'{y} World Athletics Championships', f'{y} European Athletics Championships', f'{y} World Athletics Ultimate Championship', f'Athletics at the {y} Summer Olympics', f'Athletics at the {y} Commonwealth Games']
    if y > 2026: big += [f'Athletics at the {y} Asian Games', f'{y} African Championships in Athletics']   # 2026 is already in the app
    champs += [(c, TRACK) for c in big]
    for c, evs in champs:
        out += [f"{c} – {g} {e}" for e in evs for g in ("Men's", "Women's")]
        if evs is TRACK: out += [f"{c} – Men's 110 metres hurdles", f"{c} – Women's 100 metres hurdles"]
    return out + [f"Athletics at the {y} Commonwealth Games – {g} mile" for g in ("Men's", "Women's")]


def api(**p):
    p.update(format='json', formatversion=2, maxlag=5); url = 'https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(sorted(p.items()))
    for n in range(4):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'track-results-reader/1.0'}), timeout=60)); time.sleep(1.5)
            if d.get('error', {}).get('code') != 'maxlag': return d
            time.sleep(10)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 502, 503, 504): raise
            time.sleep(min(int(e.headers.get('Retry-After') or 0) or 20 * (n + 1), 120))
    raise SystemExit('Wikipedia is busy. The next run will try again.')


def load(name, empty):
    f = os.path.join(DATA, name)
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else empty


def save(name, d):
    tmp = os.path.join(DATA, name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, separators=(',', ':'), sort_keys=name == 'state.json')
    os.replace(tmp, os.path.join(DATA, name))


def combine(state, known):
    """Everything read so far, minus past races the app already has."""
    races, rounds = {}, defaultdict(dict); had = set(known['races']); year = str(datetime.now(timezone.utc).year); today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    for p in state['pages'].values():
        for r in p.get('races', []):
            if r['date'] <= today and (r['id'] not in had or r['date'][:4] == year): races[r['id']] = r
        for name, _, _, line in p.get('rounds', []): rounds[pages.athlete_id(name)][line] = 1
    return dict(races=sorted(races.values(), key=lambda r: (r['date'], r['id'])), rounds={k: '\n'.join(v) for k, v in sorted(rounds.items())})


def main():
    known = load('known.json', None) or sys.exit('data/known.json is missing. Run the publish step first.')
    state = load('state.json', dict(pages={})); now = datetime.now(timezone.utc)
    want = titles(now.year) + (titles(now.year - 1) if now.month == 1 else [])
    changed, waiting = [], 0
    for i in range(0, len(want), 50):
        q = api(action='query', titles='|'.join(want[i:i + 50]), prop='revisions', rvprop='ids|timestamp', redirects=1)['query']
        for p in q['pages']:
            if p.get('missing') or 'revisions' not in p or not re.search(r'20\d\d', p['title']): continue
            rev = p['revisions'][0]
            if state['pages'].get(p['title'], {}).get('rev') == rev['revid']: continue
            if now - datetime.fromisoformat(rev['timestamp'].replace('Z', '+00:00')) < SETTLE: waiting += 1; continue
            changed.append((p['title'], rev['revid']))
    print(len(want), 'pages checked,', len(changed), 'changed,', waiting, 'edited too recently')
    for title, rev in changed[:MOST]:
        d = api(action='parse', oldid=rev, prop='text').get('parse')
        if not d: continue
        had = state['pages'].get(title, {})
        try: races, rounds = pages.read(title, d['text'], known['pages'], lambda *a: print('  left out:', *a))
        except Exception as e: print('  could not read', title, repr(e)); continue
        # Keep a race that has vanished from the page: far more often a bad edit than a real change.
        ids = {r['id'] for r in races}; races += [r for r in had.get('races', []) if r['id'] not in ids]
        state['pages'][title] = dict(rev=rev, races=races, rounds=rounds or had.get('rounds', []))
        print('  read', title, len(races), 'races')
    state['seen'] = now.strftime('%Y-%m-') + ('a' if now.day < 16 else 'b')   # a small change twice a month keeps the schedule switched on
    new = combine(state, known); old = load('results.json', {})
    if new != {k: old.get(k) for k in new}: save('results.json', dict(v=1, made=now.strftime('%Y-%m-%dT%H:%M:%SZ'), **new)); print('results.json updated:', len(new['races']), 'races')
    save('state.json', state)


if __name__ == '__main__': main()
