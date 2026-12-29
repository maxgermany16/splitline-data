"""Run with: python test_news.py"""
from datetime import date
from collect_news import about, articles, app_id, clean, named, published, since, stale, write_up
from auto import city_of, meet_of, renew, runners_of, same_meet, timer_rows
from collect_links import TIMERS, add_meets
import auto, collect_links, collect_news, json, re
T = date(2027, 1, 4); M = lambda id, name, start, city='': dict(id=id, name=name, start=start, end=start, city=city)
meets = [M('mil', 'Millrose Games', '2027-02-13'), M('hou', 'Houston Marathon & Half', '2027-01-17'), M('go', 'Gopher Classic', '2027-02-06', 'Minneapolis, Minnesota')]
doc = lambda s: clean(('<html><body>' + s + '</body></html>').encode())

got = articles(doc('<nav><a href="/x">A menu item with words</a></nav><a href="/news/kerr-and-hocker-meet-again"><img></a><a href="/news/1">Read more</a><a href="/news/2">Four words make headlines</a><a href="https://x.com/a">Follow us on the X</a>'), 'https://m.org/')
assert got == {'https://m.org/news/kerr-and-hocker-meet-again': 'kerr and hocker meet again', 'https://m.org/news/2': 'Four words make headlines'}
assert articles(doc('<h2>Mile field may be the best</h2><h2><a href="/news/5">Linked headline with four words</a></h2><h3>Linked headline with four words</h3>'), 'https://m.org/n') == {'https://m.org/news/5': 'Linked headline with four words', 'https://m.org/n#mile-field-may-be-the-best': 'Mile field may be the best'}
day = lambda b: published(b, clean(b)); assert day(b'<p>By Pat January 13, 2026 Millrose</p>') == '2026-01-13' and day(b'<script>{"datePublished":"2026-12-17T13:00"}</script><p>May 1, 2020</p>') == '2026-12-17' and day(b'<p>Race on Feb 1</p>') is None and day(b'<b>February 6, 2099</b><p>January 13, 2026</p>') == '2026-01-13'
people = {"Yared Nuguse": 'yared nuguse', 'Klaudia Kazimierska': 'klaudia kazimierska', 'Marta García': 'marta garcia'}
assert named('Marta Garcia and Yared Nuguse’s mile', people) == ['Marta García', 'Yared Nuguse'] and named('Nuguse and Yared', people) == []
assert about('Tinch adds Millrose Games to his season', meets, '2027-01-04') == ['mil'] and about('Mauri picks the Houston Marathon', meets, '2027-01-04') == ['hou'] and about('Houston wins again', meets, '2027-01-04') == [] == about('Tinch at the Millrose Games', meets, '2027-03-01')
assert stale('Stars set for the 2026 Millrose Games', 'https://m.org/a', ['mil'], meets) and not stale('Stars set for the 2027 Millrose Games', 'https://m.org/a', ['mil'], meets) and not stale('Mile field named', 'https://m.org/2026/12/mile', ['mil'], meets) and stale('Vote now for the best race', 'https://m.org/a', None, meets)
assert write_up([], meets, []) == ''
text = write_up([dict(kind='news', url='https://m.org/1', title='A [bad](x) @team #1', meets=['mil'], names=['Yared Nuguse'])], meets, []); assert 'Millrose Games' in text and 'Yared Nuguse' in text and '\\@team' in text and '\\[bad\\]' in text
# Meets from timers' lists
P = {'Bethel University': ['Arden Hills, Minnesota', 'McKenzie, Tennessee'], 'Snow College': ['Ephraim, Utah']}
assert city_of('Lied Center, Ames, IA', P) == 'Ames, Iowa' and city_of('Bethel University', P) is None and city_of('Bethel University', P, ('Minnesota',)) == 'Arden Hills, Minnesota' and city_of('Atlantis', P) is None
def rows(site, html): u = next(u for u in TIMERS if site in u); return [x for r in timer_rows(html.encode(), u, TIMERS[u]) if (x := meet_of(*r, P, T, u))]
f = lambda n, w, p, i=16165: f'<table><tr><td>Fri</td><td>12</td><td>{w}</td><td><a href="/meets/{i}">{n}</a></td><td>{p}</td><td><a href="/meets/{i}">View Meet ></a></td></tr></table>'
(got, why), = rows('finishedresults.com/schedule', f('Aztec SoCal Invitational', '03/12/2027 - 03/13/2027', 'Snow College'))
assert why is None and (got['name'], got['start'], got['end'], got['city'], got['venue'], got['category'], got['results']) == ('Aztec SoCal Invitational', '2027-03-12', '2027-03-13', 'Ephraim, Utah', 'Snow College', 'NCAA', 'https://www.finishedresults.com/meets/16165'), got
assert rows('finishedresults.com/schedule', f('Nowhere Open', '03/12/2027', 'Mystery College'))[0][1] == 'the city is not known' and rows('finishedresults.com/schedule', f('Lake HS League Meet', '03/12/2027', 'Snow College')) == [] == rows('finishedresults.com/schedule', f('Old Open', '03/12/2025', 'Snow College'))
w = lambda head: rows('indoor-track', f'<h3>{head}</h3><table><tr><td>Feb 6 to 7</td><td><a href="/results/2/">Snow Open</a></td><td>Bethel University</td></tr></table>')
assert w('February 2027')[0][0]['name'] == 'Snow Open' and w('February 2026') == [] == w('Season')   # no year, no meet
A = lambda n, s, c, v='', **x: dict(id=n, name=n, start=s, end=s, city=c, venue=v, **x)
assert same_meet(A('Liz Wuertz Indoor Meet', '2027-02-19', 'Waverly, Iowa'), A('Liz Wuertz Invite', '2027-02-19', 'Waverly, Iowa')) and same_meet(A('Orange Meet', '2027-02-19', 'Fullerton, California'), A('Orange & Purple Invite', '2027-02-19', 'Clemson, South Carolina')) is False
assert same_meet(A('Oak Open', '2027-02-19', 'Ames, Iowa'), A('Elm Open', '2027-02-19', 'Ames, Iowa')) is None and same_meet(A('Oak Open', '2027-02-19', 'Ames, Iowa'), A('Oak Open', '2027-02-26', 'Ames, Iowa')) is False
o = [dict(id='a', page='p', end='2027-02-01'), dict(id='b', page='p', end='2027-01-01'), dict(id='c', page='q', end='2027-02-01')]
assert renew(o, 'p', [], T) == o[:2] and [m['id'] for m in renew(o, 'p', [dict(id='z', end='2027-03-01')], T)] == ['z', 'b']   # moved or cancelled meets go, finished ones stay
collect_links.opens = lambda u: 'dead' not in u; collect_links.time = type('t', (), dict(sleep=lambda n: None)); add = dict(meets=[], unsure=[]); from datetime import datetime
new = lambda n, c, u: (dict(A(n, '2027-03-12', c), results=u), None)
add_meets(auto, {'p': [new('Aztec SoCal Invitational', 'San Diego, California', 'https://x.com/1'), new('Oak Open', 'Ames, Iowa', 'https://x.com/2'), new('Gone Open', 'Reno, Nevada', 'https://x.com/dead')]}, add, [A('Elm Open', '2027-03-12', 'Ames, Iowa')], T, datetime(2027, 1, 4))
assert [m['name'] for m in add['meets']] == ['Aztec SoCal Invitational'] and [x['name'] for x in add['unsure']] == ['Oak Open']
# Runners from an organizer's headline
who = {'Josh Kerr': ['GBR', 'M'], 'Amy Hunt': ['GBR', 'W'], 'Grant Fisher': ['USA', 'M'], 'Noah Lyles': ['USA', 'M'], 'Devynne Charlton': ['BAH', 'W'], 'No Country': ['', 'M']}
R = lambda t: runners_of(t, meets[0], who)
assert R('World Record Holder Josh Kerr Declares for NYRR Wanamaker Mile at the 119th Millrose Games') == [('Josh Kerr', 'GBR', 'Men', 'Mile')]
assert R("Amy Hunt Leads the Way in Toyota Women's 60m at 119th Millrose Games") == [('Amy Hunt', 'GBR', 'Women', '60m')] and R("Grant Fisher To Headline Burgess Family Foundation Men's 2 Mile at the 119th Millrose Games") == [('Grant Fisher', 'USA', 'Men', '2 miles')]
assert R('Devynne Charlton Will Face the Best in Millrose Games 60m Hurdles') == [('Devynne Charlton', 'BAH', 'Women', '60m hurdles')]
for t in ('Josh Kerr withdraws from the Wanamaker Mile', 'Noah Lyles to return to Millrose', 'Josh Kerr wins the Mile', 'Josh Kerr leads the mile and 3000m fields', "Josh Kerr announced as women's mile starter", 'Amy Hunt and Noah Lyles headline the 60m', 'Could Josh Kerr race the mile?', 'No Country to race the mile', 'Josh Kerr mile preview'): assert R(t) == [], t
assert app_id("Sha’Carri Richardson") == 'a-shacarri-richardson' and app_id('Kendry Menéndez') == 'a-kendry-menendez' and app_id('Calli Hauger-Thackery') == 'a-calli-hauger-thackery'
# What is new since the last list
st = {}; L = {'mil': {'results': {'url': 'https://a.com/1'}}}; ad = dict(meets=[dict(got, page='p', at='x')], unsure=[]); one = since(st, ad, L, []); assert len(one['meets']) == 1 and one['links'] == []
two = since(st, ad, {**L, 'hou': {'watch': {'url': 'https://b.com/2'}}}, [dict(id='r', meet='X 2027', division='Men', event='Mile')]); assert two == dict(meets=[], unsure=[], links=[['hou', 'watch', 'https://b.com/2']], results=["X 2027, Men's Mile"])
text = write_up([], meets, [], dict(two, runners=[dict(name='Josh Kerr', division='Men', event='Mile', meet='mil', source='https://m.org')])); assert '## Added to the app' in text and "**Josh Kerr** in the men's Mile, Millrose Games" in text and 'needs a look' not in text
# Going into the published file
from build_site import with_added, with_runners
d = lambda: dict(made='2027-01-01T00:00:00Z', meets=[A('Millrose', '2027-02-13', 'New York, New York')], races=[]); m = {k: v for k, v in got.items()}
x = d(); assert with_added(x, dict(meets=[dict(m, page='p', at='x'), dict(m, id='bad id'), dict(m, id='h', results='http://x.com/1')])) == 1 and x['meets'][1] == m
x = d(); assert with_added(x, dict(meets=[dict(m, name='Millrose Games', start='2027-02-13', end='2027-02-13', city='New York, New York')])) == 0
x = d(); k = dict(meet='Millrose', event='Mile', division='Men', id='a-josh-kerr', name='Josh Kerr', team='GBR', source='https://m.org/1'); assert with_runners(x, dict(runners=[k, k, dict(k, meet='none'), dict(k, id='a-x', name='X', team='')])) == 1 and x['races'][0]['race']['id'] == 'auto-Millrose-mile-m' and x['races'][0]['markets'] == []
print('news ok')
