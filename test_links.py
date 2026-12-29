"""Run with: python test_links.py"""
from datetime import datetime, timedelta, timezone
from collect_links import TIMERS, combine, dates, due, kind, not_old, read, words
import json
M = lambda id, name, start, end=None, site='https://host.edu/sports/track': dict(id=id, name=name, start=start, end=end or start, site=site, results=None, watch=None)
meets = [M('open', 'Liberty Open', '2027-01-22', '2027-01-23'), M('ci', 'Colorado Invitational', '2027-02-05', site='https://cu.edu/sports/track'), M('cl', 'Colorado Invitational Last Chance', '2027-02-05', site='https://cu.edu/sports/track'), M('st', "St. Mary's Classic", '2027-02-12')]
page = lambda rows: ('<ul>' + ''.join(f'<li><div>{w}</div><div>{n}</div>{a}</li>' for w, n, a in rows) + '</ul>').encode()
a = lambda t, u: f'<a href="{u}">{t}</a>'; R = 'https://timer.live/meets/80731'; at = 'https://host.edu/sports/track/schedule'
got = lambda *rows: read(page(rows), at, meets)[:2]
hit = lambda id, k, u, **x: dict(meet=id, kind=k, url=u, **x)

assert dates('Jan 22 - Jan 23', 2027) == {'2027-01-22', '2027-01-23'} == dates('January 22-23, 2027', 2030) and dates('1/22/27', 2030) == {'2027-01-22'} and dates('Feb 30', 2027) == set()
assert dates('Jan 22 12:30 PM', 2027) == {'2027-01-22'}
assert words('Univ. Invite at N.C. State') == ['university', 'invitational', 'at', 'nc', 'state']
# The right row, by name and date
assert got(('Fri Jan 22', 'Liberty Open', a('Live Results', R))) == ([hit('open', 'results', R)], [])
# Another day, last year, or another meet
for when, name in (('Jan 29', 'Liberty Open'), ('January 22, 2026', 'Liberty Open'), ('Jan 22', 'Hokie Classic')): assert got((when, name, a('Live Results', R))) == ([], []), (when, name)
# Two rows never lend each other their links
assert got(('Jan 22', 'Liberty Open', ''), ('Jan 29', 'Tolsma Invite', a('Live Results', R))) == ([], [])
# Only part of the name: a person decides
sure, unsure = got(('Jan 22', 'Liberty Invitational', a('Live Results', R))); assert sure == [] and [x['meet'] for x in unsure] == ['open']
# The longer of two names that both fit
assert [x['meet'] for x in got(('Feb 5', 'Colorado Invite Last Chance', a('Results', R)))[0]] == ['cl'] and [x['meet'] for x in got(('Feb 5', 'Colorado Invite', a('Results', R)))[0]] == ['ci']
# Kinds of link
assert kind('Live Stats', 'http://www.statbroadcast.com/events/statbroadcast.php?gid=ark') is None and kind('Results', 'https://www.flashresults.com') is None and kind('Results', 'https://www.tfrrs.org/results/97241') is None
assert kind('Watch', 'https://www.flotrack.org/events/14233') == ('watch', 'FloTrack') and kind('Watch', 'https://www.espn.com/watch') is None and kind('ESPN+', 'https://www.espn.com/watch/player/_/id/abc123') == ('watch', 'ESPN')
assert kind('Meet Information', 'https://host.edu/documents/a.pdf') == ('info', None) and kind('Live Results', 'javascript:alert(1)') is None and kind('Tickets', 'https://host.edu/tickets/1') is None
# The host's word beats others; a visitor's own file and guide don't count; a tie goes to a person
P = lambda *f: dict(sure=list(f), unsure=[])
st = lambda **p: dict(pages={k.replace('_', 'https://') + '.edu/x': v for k, v in p.items()})
assert combine(st(_away=P(hit('open', 'results', 'https://b.live/1')), _host=P(hit('open', 'results', R))), meets)[0] == {'open': {'results': dict(url=R, own=True)}}
assert combine(st(_away=P(hit('open', 'results', 'https://away.edu/r1.pdf'), hit('open', 'info', 'https://away.edu/i.pdf'))), meets) == ({}, [])
links, check = combine(st(_host=P(hit('open', 'results', R), hit('open', 'results', R + '9'))), meets); assert links == {} and len(check) == 1
# A results file from before the meet is an old one, and stays out once the meet starts. A live page is fine early.
old, new, seen = hit('open', 'results', 'https://host.edu/old.pdf'), hit('open', 'results', 'https://host.edu/new.pdf'), {}
starts = {'open': '2027-01-22'}; assert not_old([old, hit('open', 'results', R)], starts, '2027-01-10', seen) == [hit('open', 'results', R)] and not_old([old, new], starts, '2027-01-23', seen) == [new]
# How often
now = datetime(2027, 1, 21, 12, tzinfo=timezone.utc); ago = lambda h: (now - timedelta(hours=h)).isoformat()
assert due(meets[:1], ago(3), now) and not due(meets[:1], ago(2), now) and not due(meets[1:2], ago(20), now) and due(meets[1:2], ago(24), now) and due(meets, None, now)

# Timers' own lists: this year, this place, and one meet per row, or a person decides
B = dict(M('jt', 'John Thomas Terrier Classic', '2027-01-29', '2027-01-30'), city='Boston, Massachusetts', venue='BU Track & Tennis Center'); G = dict(M('go', 'Gopher Classic', '2027-02-06'), city='Minneapolis, Minnesota', venue='University of Minnesota'); W = dict(M('wi', 'Winter Invitational', '2027-02-06'), city='Ames, Iowa', venue='Lied Center')
L = 'https://lancer.trackscoreboard.com/meets/560/events'; Y = 'https://wayzataresults.com/results/2775/'; F = 'https://www.flashresults.com/2027_Meets/Indoor/x/index.htm'
def timer(site, *rows, head=''):
    u = next(u for u in TIMERS if site in u); return [[f['meet'] for f in x] for x in read(f'<h3>{head}</h3>'.encode() + page(rows), u, [B, G, W], TIMERS[u])[:2]]
live = 'Boston University Track - Boston MA - Friday & Saturday - January 29-30'
assert timer('lancer', ('2027 John Thomas Terrier Classic', live + ' 2027', a('LIVE Event-by-Event Results', L))) == [['jt'], []]
assert timer('lancer', ('John Thomas Terrier Classic', live, a('Results', L))) == [['jt'], []] and timer('lancer', ('John Thomas Terrier Classic', live.replace('Friday & Saturday', 'Thursday & Friday'), a('Results', L))) == [[], []]
assert timer('lancer', ('2026 John Thomas Terrier Classic', live, a('Results', L))) == [[], []]
assert timer('wayzata', ('Feb 6', a('Gopher Classic', Y), 'University of Minnesota'), head='February 2027') == [['go'], []] and timer('wayzata', ('Feb 6', a('Gopher Classic', Y), 'University of Minnesota'), head='February 2026') == [[], ['go']] == timer('wayzata', ('Feb 6', a('Gopher Classic', Y), 'University of Minnesota'))
assert timer('flash', ('Winter Invitational', 'February 6 - Lied Center - Ames, IA', a('Results', F))) == [['wi'], []] and timer('flash', ('Winter Invitational', 'February 6 - Ames, IA', a('Results', F.replace('2027', '2026')))) == [[], []]
assert timer('flash', ('Winter Invitational', 'February 6 - Clemson, SC', a('Results', F))) == [[], ['wi']] == timer('flash', ('HS Winter Invitational', 'February 6 - Ames, IA', a('Results', F)))
assert timer('lancer', ('2027 John Thomas Terrier Invite', live + ' 2027', a('Results', L))) == [['jt'], []] and timer('lancer', ('2027 John Thomas Terrier Invite', live.replace('Boston', 'Salem') + ' 2027', a('Results', L)))[0] == []
assert timer('flash', ('Winter Invitational', 'February 6 - Ames, IA', a('Results', 'https://elsewhere.com/1'))) == [[], []]
def flat(*items):
    u = 'https://lancertiming.com/'; b = 'Update December 28, 2026 ' + ''.join(f'<p>{x}</p><table><tr><td>' + ' '.join(a('Results', l) for l in ls) + '</td></tr></table>' for x, ls in items)
    return [[f['url'] for f in x] for x in read(f'<div>{b}</div>{"<p>Clients</p>" * 200}'.encode(), u, [B, G, W], TIMERS[u])[:2]]
bu = '2026-27 John Thomas Terrier Classic Boston University Track - Boston MA - Friday-Saturday - January 29-30'; other = 'Cape Ann League Meet TRACK at New Balance - Boston MA - Friday - January 29'; L2, L3 = L.replace('560', '561'), L.replace('560', '562')
assert flat((other, [L2]), (bu, [L]), (other, [L3])) == [[L], []] == flat((bu, [L]), (other, [L2])) and flat((bu, [L, L2]), (other, [L3])) == [[], [L, L2]]
assert combine(dict(pages={'https://x.com/': dict(sure=[], unsure=[hit('open', 'results', L, row='x')], timer=True)}), meets, [['open', L]])[0] == {'open': {'results': dict(url=L, own=False)}}
assert combine(dict(pages={'https://lancertiming.com/': dict(P(hit('open', 'results', L)), timer=True), 'https://away.edu/x': P(hit('open', 'results', 'https://b.live/1'))}), meets)[0] == {'open': {'results': dict(url=L, own=False)}}

from build_site import with_links
base = lambda **x: dict(M('open', 'Liberty Open', '2027-01-22'), **x); d = lambda *m: dict(made='2026-12-24T04:49:00.500Z', meets=list(m)); f = lambda **x: dict(made='2026-12-01T00:00:00Z', links={'open': x})
x = d(base(results='https://timer.com', timer=True)); assert with_links(x, f(results=dict(url=R, own=False))) == 1 and x['meets'][0]['results'] == R and 'timer' not in x['meets'][0] and x['made'] > '2026-12-24T04:49:01'
x = d(base(results='https://penn.com/r')); assert with_links(x, f(results=dict(url=R, own=False))) == 0 and x['made'] == '2026-12-24T04:49:00.500Z'
x = d(base(info='https://host.edu/guide.pdf')); assert with_links(x, f(info=dict(url='https://host.edu/all', own=True))) == 0
print('links ok')
