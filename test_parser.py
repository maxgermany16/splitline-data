"""Checks the reader against small pages, good and bad."""
import parser as p
def page(rows, info='March 5, 2027', head='Men', cap="Men's 1500 metres"):
    r = ''.join(f'<tr><td>{a}</td><td>{n}</td><td>{c}</td><td>{t}</td></tr>' for a, n, c, t in rows)
    return f'<div><table class="infobox"><tr><th>Dates</th><td>{info}</td></tr></table><h2>Results</h2><h3>{head}</h3><table class="wikitable"><caption>{cap}</caption><tbody><tr><th>Place</th><th>Athlete</th><th>Country</th><th>Time</th></tr>{r}</tbody></table></div>'
good = [('1', '<a title="Ann One" href="/wiki/Ann_One">Ann One</a>', 'Kenya', '3:31.10'), ('2', 'Bea Two', 'France', '3:31.45[1]'), ('3', 'Cy Three', 'Spain', '3:33.00 PB'), ('', 'Di Four', 'Italy', 'DNF')]
read = lambda rows, **k: p.read('2027 Millrose Games', page(rows, **k), {'Ann One': 'Ann O. One'})[0]
r, = read(good)
assert r['id'] == 'millrose-games-2027-men-1500m' and r['date'] == '2027-03-05' and r['division'] == 'Men' and r['event'] == '1500m', r
assert r['rows'] == [['Ann O. One', 'KEN', 1, '3:31.10'], ['Bea Two', 'FRA', 2, '3:31.45'], ['Cy Three', 'ESP', 3, '3:33.00'], ['Di Four', 'ITA', None, 'DNF']], r['rows']
assert not read([]) and not read(good[:2]) and not read(good[1:])
assert not read([good[0], ('2', 'Bea Two', 'France', '3:30.00'), good[2]]), 'times out of order'
assert not read([('1', 'Ann One', 'Kenya', '0:31.10'), *good[1:]]), 'impossible time'
assert not read(good, info='To be announced'), 'no date'
assert not read(good, cap="Men's shot put")
for cap, ev in (("Men's 5 kilometres", '5K'), ("Women's 5 km", '5K'), ("Men's road mile", 'Road mile'), ("Men's 5000 metres", '5000m'), ("Men's half marathon", 'Half marathon'), ("Mixed 5 kilometres team", None)): assert p.event(cap) == ev, cap
print('parser ok')
