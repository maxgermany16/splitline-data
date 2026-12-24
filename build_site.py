"""Builds the folder that gets published: each file is named after its contents, and latest.json says which to use."""
import hashlib, json, os, shutil
from collections import Counter
from datetime import datetime, timedelta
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


def main():
    shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT); latest = {}
    for kind in ('results', 'schedule'):
        f = os.path.join(HERE, 'data', kind + '.json')
        if not os.path.exists(f): continue
        text = open(f, encoding='utf-8').read(); d = json.loads(text)
        extra = os.path.join(HERE, 'data', 'links.json')
        if kind == 'schedule' and os.path.exists(extra): print(with_links(d, json.load(open(extra, encoding='utf-8'))), 'meets have newer links'); text = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
        assert d['v'] == 1 and len(text) < 1_400_000, f'{kind}.json is the wrong version or too large'
        name = f"{kind}-{hashlib.sha256(text.encode()).hexdigest()[:12]}.json"; latest[kind] = name
        open(os.path.join(OUT, name), 'w', encoding='utf-8').write(text)
    json.dump(latest, open(os.path.join(OUT, 'latest.json'), 'w')); print(latest)


if __name__ == '__main__': main()
