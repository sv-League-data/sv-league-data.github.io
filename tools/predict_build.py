#!/usr/bin/env python3
"""勝敗予想ページ(predict.html)用のデータを作る。

使い方: リポジトリのルートで
    python3 tools/predict_build.py /tmp/svd/data.json

- data.json(fetch.py の出力)の試合を predict/games.json に足していく(古い試合も残す)。
- predict/config.js に Firebase の projectId が入っていれば、Firestore から全員の予想を読み、
  試合開始前に出された予想だけを採点して predict/ranking.json を作る。
  あわせて各試合の「みんなの予想」(ホーム/アウェイの票数)を games.json に入れる。
"""
import datetime, glob, json, os, re, sys, unicodedata, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'predict')
JST = datetime.timezone(datetime.timedelta(hours=9))
MIN_FOR_RATE = 10  # 的中率順に載る最低予想数(ページ側と合わせる)
# 公開前の動作確認で作ったテスト用アカウント(集計に入れない)
EXCLUDE = {'XIw331529taDo34VrpC33PCUhpx2', '1Ff8JsX0DqZBN0gXT6qLWbnxyWP2'}


def nf(s):
    return unicodedata.normalize('NFKC', s)


def rd(p):
    return open(os.path.join(ROOT, p), encoding='utf-8').read()


# ---------- teams(update.py と同じ方法でコードと略称を引く) ----------
TEAM = {}
for f in sorted(glob.glob(os.path.join(ROOT, 'teams', '*.html'))):
    code = os.path.basename(f)[:-5]
    TEAM[code] = dict(full=re.search(r'<h1>(.*?)</h1>', open(f, encoding='utf-8').read()).group(1), short=None)
for p in ['men.html', 'women.html', 'index.html']:
    for code, s in re.findall(r'<a href="teams/(\w+)\.html">([^<]+)</a>', rd(p)):
        if s != TEAM[code]['full']:
            TEAM[code]['short'] = s
# 直近・次の試合欄に出ていないチームは略称が拾えないので、predict/games.json の略称で補う
try:
    for x in json.load(open(os.path.join(OUT, 'games.json'), encoding='utf-8'))['games']:
        for code, s in ((x['h'], x['hn']), (x['a'], x['an'])):
            if code in TEAM and not TEAM[code]['short'] and s != TEAM[code]['full']:
                TEAM[code]['short'] = s
except FileNotFoundError:
    pass
BY = {nf(v['full']): k for k, v in TEAM.items()}
BY.update({nf(v['short']): k for k, v in TEAM.items() if v['short']})


def short(code):
    return TEAM[code]['short'] or TEAM[code]['full']


# ---------- games ----------
def load(p, default):
    try:
        return json.load(open(p, encoding='utf-8'))
    except FileNotFoundError:
        return default


D = json.load(open(sys.argv[1], encoding='utf-8'))
old = {x['id']: x for x in load(os.path.join(OUT, 'games.json'), {'games': []})['games']}
games = dict(old)
for g in ('men', 'women'):
    for x in D[g]['games']:
        if not x['id']:
            continue
        h, a = BY[nf(x['home'])], BY[nf(x['away'])]
        prev = old.get(x['id'], {})
        # 終わった試合は公式に開始時刻が出なくなるので、前に取れた時刻を残す
        tm = x['time'] or prev.get('time', '')
        date = '%04d-%02d-%02d' % (x['y'], x['m'], x['d'])
        res = None
        if x['hs'] != '' and x['as_'] != '':
            res = 'h' if int(x['hs']) > int(x['as_']) else 'a'
        games[x['id']] = dict(id=x['id'], g=g, date=date, time=tm,
                              start='%sT%s:00+09:00' % (date, tm or '00:00'),
                              label=x['label'], venue=x['venue'], h=h, a=a, hn=short(h), an=short(a),
                              hs=x['hs'], as_=x['as_'], res=res, votes=prev.get('votes', {'h': 0, 'a': 0}))


# ---------- Firestore ----------
def config():
    t = rd('predict/config.js')
    m = re.search(r'projectId:\s*"([^"]*)"', t)
    k = re.search(r'apiKey:\s*"([^"]*)"', t)
    pid = m.group(1) if m else ''
    return (pid, k.group(1) if k else '') if pid and not pid.startswith('YOUR') else ('', '')


def docs(pid, key, coll):
    out, tok = [], ''
    while True:
        q = {'pageSize': 1000}
        if key:
            q['key'] = key
        if tok:
            q['pageToken'] = tok
        url = 'https://firestore.googleapis.com/v1/projects/%s/databases/(default)/documents/%s?%s' % (
            pid, coll, urllib.parse.urlencode(q))
        r = json.load(urllib.request.urlopen(url, timeout=60))
        for d in r.get('documents', []):
            f = {k: list(v.values())[0] for k, v in d.get('fields', {}).items()}
            f['_id'] = d['name'].rsplit('/', 1)[1]
            out.append(f)
        tok = r.get('nextPageToken')
        if not tok:
            return out


def ts(s):
    return datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))


pid, key = config()
ranking = None
if pid:
    names = {u['_id']: u.get('name', '')[:16] for u in docs(pid, key, 'users') if u['_id'] not in EXCLUDE}
    preds = docs(pid, key, 'predictions')
    votes = {}
    stat = {}
    valid = 0
    for p in preds:
        gm = games.get(p.get('game'))
        if p.get('uid') in EXCLUDE:
            continue
        if not gm or p.get('pick') not in ('h', 'a') or p['_id'] != '%s_%s' % (p.get('uid'), p.get('game')):
            continue
        # 試合開始以降に出された(変えられた)予想は数えない
        if ts(p['at']) >= datetime.datetime.fromisoformat(gm['start']):
            continue
        valid += 1
        v = votes.setdefault(gm['id'], {'h': 0, 'a': 0})
        v[p['pick']] += 1
        if gm['res']:
            s = stat.setdefault(p['uid'], {'n': 0, 'hit': 0, 'men': [0, 0], 'women': [0, 0]})
            ok = p['pick'] == gm['res']
            s['n'] += 1
            s['hit'] += ok
            s[gm['g']][0] += 1
            s[gm['g']][1] += ok
    for gid, gm in games.items():
        gm['votes'] = votes.get(gid, {'h': 0, 'a': 0})
    rows = [dict(uid=u, name=names.get(u) or '名無しさん', **s) for u, s in stat.items()]
    rows.sort(key=lambda r: (-r['hit'], -r['hit'] / r['n'], r['name']))
    ranking = dict(min_for_rate=MIN_FOR_RATE,
                   players=len(names), predictions=valid, rows=rows)

lst = sorted(games.values(), key=lambda x: (x['start'], x['g'], x['id']))
os.makedirs(OUT, exist_ok=True)


def dump(name, obj):
    p = os.path.join(OUT, name)
    t = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
    if not os.path.exists(p) or open(p, encoding='utf-8').read() != t:
        open(p, 'w', encoding='utf-8').write(t)
        print('wrote', name)


dump('games.json', {'games': lst})
if ranking is not None:
    dump('ranking.json', ranking)
print('games', len(lst), 'firebase', pid or '(未設定)', 'ranked', len(ranking['rows']) if ranking else '-')
