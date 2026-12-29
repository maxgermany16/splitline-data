"""Run with: python test_news.py"""
from datetime import date
from collect_news import about, articles, clean, named, new_meets, published, stale, write_up
from collect_links import TIMERS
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
u = next(u for u in TIMERS if 'wayzataresults' in u); row = lambda n, w, p, i: f'<tr><td>{w}</td><td><a href="/results/{i}/">{n}</a></td><td>{p}</td></tr>'
found = new_meets(doc('<table>' + row('Gopher Classic', 'Feb 6', 'University of Minnesota', 1) + row('Snow Open', 'Feb 6', 'Bethel University', 2) + row('Lake HS Meet', 'Feb 6', 'Bethel University', 3) + row('Fall Open', 'Dec 1, 2026', 'Bethel University', 4) + '</table>'), u, TIMERS[u], meets, T)
assert list(found) == ['https://wayzataresults.com/results/2/'], found
assert write_up([], meets, []) == ''
text = write_up([dict(kind='news', url='https://m.org/1', title='A [bad](x) @team #1', meets=['mil'], names=['Yared Nuguse'])], meets, []); assert 'Millrose Games' in text and 'Yared Nuguse' in text and '\\@team' in text and '\\[bad\\]' in text
print('news ok')
