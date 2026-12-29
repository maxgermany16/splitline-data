"""Builds the folder that gets published: each file is named after its contents, and latest.json says which to use."""
import hashlib, json, os, shutil
from collections import Counter
from datetime import datetime, timedelta
import re
from auto import same_meet
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'site')


def with_links(d, found):
    """The schedule plus links found by collect_links.py. Links entered by hand stay unless the host has a better one."""
    shared = Counter(m.get('info') for m in d['meets']); new = Counter(v['info']['url'] for v in found['links'].values() if 'info' in v); n = 0
    for m in d['meets']:
        f = found['links'].get(m['id'], {}); was = json.dumps(m)
        if 'results' in f and (not m['results'] or m.get('timer') or f['results']['own']): m['results'] = f['results']['url']; m.pop('timer', None)
        if 'watch' in f and (not m['watch'] or m['watch'].get('lastYear') or m['watch']['name'] == f['watch']['name']): m['watch'] = dict(name=f['watch']['name'], url=f['watch']['url'])
        # A guide for this meet alone beats a page about all of a host's meets.
        if 'info' in f and (not m.get('info') or shared[m['info']] > 1 and new[f['info']['url']] == 1): m['info'] = f['info']['url']
        n += json.dumps(m) != was
    if n:   # phones only take a schedule newer than the one they have
        after = datetime.fromisoformat(d['made'].replace('Z', '+00:00')) + timedelta(seconds=1); at = max(after, datetime.fromisoformat(found['made'].replace('Z', '+00:00')))
        d['made'] = at.strftime('%Y-%m-%dT%H:%M:%SZ') if at != after else at.isoformat().replace('+00:00', 'Z')
    return n


OK_LINK = re.compile(r'https://[^\s"<>\\]{4,900}$')


def with_added(d, added):
    """The schedule plus meets found on timers' lists. One of ours for the same meet always wins. Phones refuse a file
    with a single bad entry, so anything odd is left out here."""
    n = 0; ids = {m['id'] for m in d['meets']}; ours = list(d['meets'])
    for m in added.get('meets', []):
        good = re.fullmatch(r'[\w-]{1,140}', m['id']) and 0 < len(m['name']) <= 120 and 0 < len(m['city']) <= 100 and len(m.get('venue', 'x')) <= 120 and re.fullmatch(r'20\d\d-\d\d-\d\d', m['start']) and m['start'] <= m['end'] and OK_LINK.match(m['results']) and OK_LINK.match(m['site'])
        if not good or m['id'] in ids or any(same_meet(m, x) for x in ours): continue
        d['meets'].append({k: v for k, v in m.items() if k not in ('page', 'at')}); ids.add(m['id']); n += 1
    d['meets'].sort(key=lambda m: m['start'])
    return n


def with_runners(d, found):
    """The start lists plus runners organizers named in a headline. No picks are made from these."""
    meets = {m['id']: m for m in d['meets']}; n = 0; when = {}
    for r in d['races']: when.setdefault(r['race']['meetId'], r['race']['startsAt'])
    for f in found.get('runners', []):
        m = meets.get(f['meet'])
        if not m or not OK_LINK.match(f['source']) or not re.fullmatch(r'[A-Z]{3}', f['team']): continue
        race = next((r for r in d['races'] if (r['race']['meetId'], r['race']['event'], r['race']['division']) == (f['meet'], f['event'], f['division'])), None)
        if race and race['race']['resultsAt'] is not None: continue
        if not race:
            at = when.get(f['meet']) or int(datetime.fromisoformat(m['start'] + 'T17:00:00+00:00').timestamp() * 1000)
            race = dict(list=[], race=dict(id=f"auto-{f['meet']}-{re.sub(r'[^a-z0-9]+', '-', f['event'].lower())}-{f['division'][0].lower()}", meetId=f['meet'], division=f['division'], event=f['event'], round='Final', startsAt=at, entrants=[], resultsAt=None, cancelled=False, source=f['source'], timeTBA=True, partial=True), markets=[]); d['races'].append(race)
        if any(e['id'] == f['id'] for e in race['race']['entrants']): continue
        race['list'].append(dict(id=f['id'], name=f['name'], team=f['team'])); race['race']['entrants'].append(dict(id=f['id'], name=f['name'], team=f['team'], status='entered', place=None, ms=None)); n += 1
    return n


def later(d, made):
    """Phones only take a schedule newer than the one they have."""
    if made and datetime.fromisoformat(made.replace('Z', '+00:00')) > datetime.fromisoformat(d['made'].replace('Z', '+00:00')): d['made'] = made


def main():
    shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT); latest = {}
    for kind in ('results', 'schedule'):
        f = os.path.join(HERE, 'data', kind + '.json')
        if not os.path.exists(f): continue
        text = open(f, encoding='utf-8').read(); d = json.loads(text)
        extra = os.path.join(HERE, 'data', 'links.json')
        if kind == 'schedule' and os.path.exists(extra): print(with_links(d, json.load(open(extra, encoding='utf-8'))), 'meets have newer links')
        if kind == 'schedule':
            for name, use in (('added.json', with_added), ('runners.json', with_runners)):
                f = os.path.join(HERE, 'data', name)
                if os.path.exists(f): x = json.load(open(f, encoding='utf-8')); print(use(d, x), 'from', name); later(d, x.get('made'))
            text = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
        assert d['v'] == 1 and len(text) < 1_400_000, f'{kind}.json is the wrong version or too large'
        name = f"{kind}-{hashlib.sha256(text.encode()).hexdigest()[:12]}.json"; latest[kind] = name
        open(os.path.join(OUT, name), 'w', encoding='utf-8').write(text)
    json.dump(latest, open(os.path.join(OUT, 'latest.json'), 'w')); print(latest)


if __name__ == '__main__': main()
