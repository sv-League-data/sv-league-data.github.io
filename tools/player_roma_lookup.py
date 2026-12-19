"""選手名のローマ字表記を Wikipedia / Wikidata から探して tools/player_roma.json を作る。

日本語版Wikipediaに選手名の記事があり、Wikidata で「人物・バレーボール選手」と確認でき、
記事の本文に今の所属チーム（または旧チーム名、tools/player_roma_teams.json）が書かれている選手だけを採用する。
推測では足さない。選手が入れ替わったときに、リポジトリのルートで
`python3 tools/player_roma_lookup.py` → `python3 tools/player_roma.py` の順に実行する。
"""
import os, re, json, time, urllib.request, urllib.parse, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'svdata-roma-lookup/1.0 (fan site tool)'}
def get(url, params):
    body = urllib.parse.urlencode(params).encode()
    for k in range(4):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, data=body, headers=UA), timeout=30))
        except Exception as e:
            print(repr(e), file=sys.stderr); time.sleep(2 + k * 3)
    raise SystemExit('fail ' + u)
html = open(os.path.join(ROOT, 'players.html'), encoding='utf-8').read()
players = []
for m in re.finditer(r'<article class="pc"[^>]*data-g="(\w+)" data-t="(\w+)"[^>]*>.*?href="(?:players/|teams/\w+\.html#)(\w+?)(?:\.html)?"><h3>([^<]+)</h3><div class="team">([^<]+)</div>', html, re.S):
    players.append(dict(g=m[1], t=m[2], id=m[3], name=m[4], team=m[5]))
print(len(players), file=sys.stderr)
def cands(n):
    a = n.replace(' ', '').replace('\u3000', '')
    out = [a, a + ' (バレーボール)']
    if ' ' in n: out.insert(1, n)
    return out
TEAMKEY = json.load(open(os.path.join(ROOT, 'tools', 'player_roma_teams.json'), encoding='utf-8'))
title_of = {}
allt = sorted({c for p in players for c in cands(p['name'])})
pages = {}
for i in range(0, len(allt), 50):
    r = get('https://ja.wikipedia.org/w/api.php', {'action': 'query', 'format': 'json', 'titles': '|'.join(allt[i:i+50]), 'redirects': 1, 'prop': 'pageprops'})
    q = r['query']
    norm = {x['from']: x['to'] for x in q.get('normalized', [])}
    red = {x['from']: x['to'] for x in q.get('redirects', [])}
    byt = {p['title']: p for p in q['pages'].values() if 'missing' not in p}
    for t in allt[i:i+50]:
        t2 = norm.get(t, t); t2 = red.get(t2, t2)
        if t2 in byt: pages[t] = byt[t2]
    time.sleep(0.5)
res = {}
for p in players:
    for c in cands(p['name']):
        pg = pages.get(c)
        if not pg or 'disambiguation' in pg.get('pageprops', {}): continue
        qid = pg.get('pageprops', {}).get('wikibase_item')
        if qid: res[p['id']] = dict(p, title=pg['title'], qid=qid, intro=''); break
titles = sorted({v['title'] for v in res.values()})
text = {}
for i in range(0, len(titles), 50):
    r = get('https://ja.wikipedia.org/w/api.php', {'action': 'query', 'format': 'json', 'formatversion': 2, 'titles': '|'.join(titles[i:i+50]), 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main'})
    for pg in r['query']['pages']:
        if 'revisions' in pg: text[pg['title']] = pg['revisions'][0]['slots']['main']['content']
    time.sleep(1)
for v in res.values():
    t = text.get(v['title'], '')
    keys = [v['team']] + [k for k in TEAMKEY.get(v['t'], [])]
    v['team_ok'] = any(k in t for k in keys)
qids = sorted({v['qid'] for v in res.values()})
lab = {}
for i in range(0, len(qids), 50):
    r = get('https://www.wikidata.org/w/api.php', {'action': 'wbgetentities', 'format': 'json', 'ids': '|'.join(qids[i:i+50]), 'props': 'labels|claims', 'languages': 'en'})
    for q, e in r['entities'].items():
        en = e.get('labels', {}).get('en', {}).get('value')
        p31 = [c['mainsnak'].get('datavalue', {}).get('value', {}).get('id') for c in e.get('claims', {}).get('P31', [])]
        vb = any(c['mainsnak'].get('datavalue', {}).get('value', {}).get('id') in ('Q1734', 'Q15117302') for k in ('P641', 'P106') for c in e.get('claims', {}).get(k, []))
        lab[q] = (en, 'Q5' in p31 and vb)
    time.sleep(0.5)
for v in res.values():
    v['en'], v['human'] = lab.get(v['qid'], (None, False))
ok = [v for v in res.values() if v['en'] and v['human'] and v['team_ok']]
out = {v['id']: {'name': v['name'], 'en': v['en'], 'wikidata': v['qid']} for v in sorted(ok, key=lambda v: v['id'])}
json.dump(out, open(os.path.join(ROOT, 'tools', 'player_roma.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('roma: players', len(players), 'found', len(res), 'adopted', len(ok), file=sys.stderr)
