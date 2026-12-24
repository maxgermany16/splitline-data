"""Builds the folder that gets published: each file is named after its contents, and latest.json says which to use."""
import hashlib, json, os, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'site')
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT); latest = {}
for kind in ('results', 'schedule'):
    f = os.path.join(HERE, 'data', kind + '.json')
    if not os.path.exists(f): continue
    text = open(f, encoding='utf-8').read(); d = json.loads(text)
    assert d['v'] == 1 and len(text) < 1_400_000, f'{kind}.json is the wrong version or too large'
    name = f"{kind}-{hashlib.sha256(text.encode()).hexdigest()[:12]}.json"; latest[kind] = name
    open(os.path.join(OUT, name), 'w', encoding='utf-8').write(text)
json.dump(latest, open(os.path.join(OUT, 'latest.json'), 'w')); print(latest)
