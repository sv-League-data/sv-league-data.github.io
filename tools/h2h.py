"""チームページの「今季の対戦成績」（<!--h2h-->…<!--/h2h-->）。match_build.py から毎回呼ぶ（何度実行しても同じ結果）。

- 今季レギュラーシーズン（2026年10月〜2027年4月、ラベルに「第N節」がある試合）の全日程・結果を games/season.json に月ごとに保存する。
  data.json にある月（前月〜翌月）はそれで上書きし、それ以外の月だけ公式の日程ページ（www.svleague.jp/match/sv/<男女>/）から取る。
  取り直すのは、まだ取っていない月、終わったはずの試合に結果が入っていない月（1日1回まで）、先の月（7日ごと）だけ。
- チームページに、対戦相手ごとの勝敗・勝点・セット数・各試合のスコア（試合ページへのリンク）と残りの対戦日、
  ホーム/アウェイ・フルセットなどの内訳、全試合の日程・結果（折りたたみ）を出す。
"""
import datetime
import glob
import json
import os
import re
import subprocess
import time
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = 'https://www.svleague.jp'
SEASON = [(2026, 10), (2026, 11), (2026, 12), (2027, 1), (2027, 2), (2027, 3), (2027, 4)]
CACHE = 'games/season.json'
AD = '\n\n<aside class="ad" aria-label="広告"></aside>'
REG = re.compile(r'第\d+節')


def _get(url):
    for i in range(3):
        r = subprocess.run(['curl', '-sL', '--max-time', '60', url], capture_output=True)
        if r.returncode == 0:
            return r.stdout.decode('utf-8', 'replace')
        time.sleep(2)
    raise RuntimeError('fetch failed: ' + url)


def _strip(x):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', x)).strip()


def fetch_month(g, y, mo):
    """fetch.py と同じ形の試合リスト（公式の月の日程ページ）"""
    t = _get('%s/match/sv/%s/?s=2026&y=%d&m=%d' % (B, g, y, mo))
    games = []
    for dd in sorted(set(int(x) for x in re.findall(r'id="div_day_(\d+)"', t))):
        a = _get('%s/match/sv/%s/?s=2026&y=%d&m=%d&d=%d&mode=ajax' % (B, g, y, mo, dd))
        time.sleep(0.3)
        for blk in re.findall(r'<dt>(.*?)</dd>', a, re.S):
            v = re.search(r'<p class="reset">(.*?)</p>', blk, re.S)
            lb = re.search(r'<b>(.*?)</b>', blk, re.S)
            lis = re.findall(r'<li class="[^"]*">\s*<em>(HOME|AWAY)</em>(.*?)</li>', blk, re.S)
            if not (v and lb and len(lis) == 2):
                continue
            teams, sets = [], []
            for side, body in lis:
                teams.append(unicodedata.normalize('NFKC', _strip(re.search(r'<b>(.*?)</b>', body, re.S).group(1))))
                sp = re.findall(r'<span>(.*?)</span>', body, re.S)
                sets.append(sp[-1].strip() if sp else '')
            tm = re.search(r'<div class="time">(.*?)</div>', blk, re.S)
            tm = re.search(r'(\d{1,2}:\d{2})', _strip(tm.group(1))) if tm else None
            det = re.search(r'/match/detail/(\d+)/', blk)
            live = ''
            if sets[0].isdigit() and sets[1].isdigit() and max(int(sets[0]), int(sets[1])) < 3:
                live, sets = '%s-%s' % (sets[0], sets[1]), ['', '']
            games.append(dict(y=y, m=mo, d=dd, label=_strip(lb.group(1)), venue=_strip(v.group(1)), home=teams[0], away=teams[1],
                              hs=sets[0], as_=sets[1], live=live, time=tm.group(1) if tm else '', id=det.group(1) if det else ''))
    # 範囲外の月は別の月の日程が返ることがあるので、その月の試合だけ残す
    return [x for x in games if (x['y'], x['m']) == (y, mo)]


def _done(x):
    return x.get('hs', '').isdigit() and x.get('as_', '').isdigit()


def season_games(data, today):
    """{g: [試合, ...]}（今季レギュラーシーズンの全試合、日付順）。games/season.json を更新する"""
    p = os.path.join(ROOT, CACHE)
    cache = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    cache.setdefault('fetched', {})
    for g in ('men', 'women'):
        months = cache.setdefault(g, {})
        fresh = {}
        for x in data[g]['games']:
            fresh.setdefault('%d-%02d' % (x['y'], x['m']), []).append(x)
        for k, v in fresh.items():
            months[k] = v
            cache['fetched']['%s-%s' % (g, k)] = today.isoformat()
        for y, mo in SEASON:
            k = '%d-%02d' % (y, mo)
            if k in fresh:
                continue
            last = cache['fetched'].get('%s-%s' % (g, k))
            age = (today - datetime.date.fromisoformat(last)).days if last else None
            first = datetime.date(y, mo, 1)
            stale = any(not _done(x) and datetime.date(x['y'], x['m'], x['d']) < today for x in months.get(k, []))
            if last is None or (stale and age >= 1) or (first > today and age >= 7):
                try:
                    months[k] = fetch_month(g, y, mo)
                    cache['fetched']['%s-%s' % (g, k)] = today.isoformat()
                    print('h2h: fetched %s %s (%d games)' % (g, k, len(months[k])))
                except Exception as e:
                    print('h2h: fetch skip', g, k, e)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(json.dumps(cache, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
    out = {}
    for g in ('men', 'women'):
        seen, lst = set(), []
        for k in sorted(cache[g]):
            for x in cache[g][k]:
                key = x.get('id') or (x['y'], x['m'], x['d'], x['home'], x['away'])
                if key in seen or not REG.search(x.get('label', '')):
                    continue
                seen.add(key)
                lst.append(x)
        lst.sort(key=lambda x: (x['y'], x['m'], x['d'], x.get('time', ''), x.get('id', '')))
        out[g] = lst
    return out


def _order(g):
    """sim/standings.json の順位の順と、表示用の順位（女子は「東1位」のように地区内の順位）"""
    try:
        s = json.load(open(os.path.join(ROOT, 'sim', 'standings.json'), encoding='utf-8'))[g]
    except Exception:
        return [], {}
    lab, cnt = {}, {}
    for t in s:
        c = t.get('conf', '')
        cnt[c] = cnt.get(c, 0) + 1
        lab[t['code']] = '%s%d位' % (c[:1], cnt[c])
    return [t['code'] for t in s], lab


def _pts(me, op):
    if me > op:
        return 3 if op <= 1 else 2
    return 1 if me == 2 else 0


def _md(x):
    return '%d/%d' % (x['m'], x['d'])


def section(code, g, games, T, esc, WD, game_li):
    short, full, league = T
    order, label = _order(g)
    mine = []
    for x in games:
        hc, ac = short.get(x['home']), short.get(x['away'])
        if code in (hc, ac) and hc and ac:
            mine.append((x, hc == code, ac if hc == code else hc))
    if not mine:
        return ''
    opp = {}
    tot = {'w': 0, 'l': 0, 'pt': 0, 'sw': 0, 'sl': 0}
    split = {k: [0, 0] for k in ('home', 'away', 'full', 'str')}
    nxt = None
    for x, home, oc in mine:
        o = opp.setdefault(oc, {'w': 0, 'l': 0, 'pt': 0, 'sw': 0, 'sl': 0, 'chips': [], 'left': 0})
        has_page = x.get('id') and os.path.exists(os.path.join(ROOT, 'games', '%s.html' % x['id']))
        ha = 'H' if home else 'A'
        if _done(x):
            me, op = (int(x['hs']), int(x['as_'])) if home else (int(x['as_']), int(x['hs']))
            won = me > op
            for d in (o, tot):
                d['w' if won else 'l'] += 1
                d['pt'] += _pts(me, op)
                d['sw'] += me
                d['sl'] += op
            split['home' if home else 'away'][0 if won else 1] += 1
            if me + op == 5:
                split['full'][0 if won else 1] += 1
            if op == 0 or me == 0:
                split['str'][0 if won else 1] += 1
            href = '../games/%s.html' % x['id'] if has_page else ('%s/match/detail/%s/' % (B, x['id']) if x.get('id') else '')
            tip = '%s %s %s %d-%d' % (_md(x), 'ホーム' if home else 'アウェイ', x['venue'], me, op)
            inner = '<small>%s %s</small>%s%d-%d' % (_md(x), ha, '○' if won else '●', me, op)
            cls = 'h2h-g w' if won else 'h2h-g'
        else:
            o['left'] += 1
            if nxt is None:
                nxt = (x, oc)
            href = '../games/%s.html' % x['id'] if has_page else ''
            tip = '%s %s %s %s' % (_md(x), 'ホーム' if home else 'アウェイ', x['venue'], x.get('time') or '')
            inner = '<small>%s %s</small>%s' % (_md(x), ha, ('試合中' if x.get('live') else (x.get('time') or '予定')))
            cls = 'h2h-g u'
        if href:
            rel = ' rel="noopener"' if href.startswith('http') else ''
            o['chips'].append('<a class="%s" href="%s"%s title="%s">%s</a>' % (cls, href, rel, esc(tip.strip()), inner))
        else:
            o['chips'].append('<span class="%s" title="%s">%s</span>' % (cls, esc(tip.strip()), inner))
    done_n = tot['w'] + tot['l']
    left = len(mine) - done_n
    name = full.get(code, code)
    lead = '2026-27レギュラーシーズンの全%d試合(終了%d・残り%d)。' % (len(mine), done_n, left)
    if done_n:
        lead += '%sは今季%d勝%d敗・勝点%d・セット%d-%d。' % (name, tot['w'], tot['l'], tot['pt'], tot['sw'], tot['sl'])
    lead += '相手ごとの勝敗と各試合のスコア(押すと試合の詳細へ)、残りの対戦日です。'
    body = '<section id="h2h"><div class="wrap"><h2>今季の対戦成績</h2><p class="lead">%s</p>' % esc(lead)

    def tile(label, wl, note=''):
        return '<div><small>%s</small><b>%d勝%d敗</b>%s</div>' % (label, wl[0], wl[1], ('<span>%s</span>' % note) if note else '')
    tiles = [tile('ホーム', split['home']), tile('アウェイ', split['away']), tile('フルセット', split['full']),
             tile('ストレート', split['str'], '3-0の勝ち・負け')]
    if nxt:
        x, oc = nxt
        tiles.append('<div><small>次の対戦</small><b class="nx">%s</b><span>%s(%s) %s</span></div>' % (
            esc(short_of(T, oc)), _md(x), WD[datetime.date(x['y'], x['m'], x['d']).weekday()], 'ホーム' if short.get(x['home']) == code else 'アウェイ'))
    body += '<div class="h2h-sum">%s</div>' % ''.join(tiles)

    rank = {c: i for i, c in enumerate(order)}
    rows = sorted(opp.items(), key=lambda kv: (rank.get(kv[0], 99), kv[0]))
    body += '<div class="scroll"><table class="tbl h2h"><tr><th>相手</th><th class="n">勝敗</th><th class="n hide">勝点</th><th class="n hide">セット</th><th>試合(H=ホーム A=アウェイ)</th></tr>'
    for oc, o in rows:
        n = o['w'] + o['l']
        pct = round(100 * o['w'] / n) if n else 0
        rk = (label[oc] + ' ・ ') if oc in label else ''
        note = rk + ('残り%d試合' % o['left'] if o['left'] else '対戦終了')
        wl = '<b>%d-%d</b><div class="wl"><i style="width:%d%%"></i></div>' % (o['w'], o['l'], pct) if n else '<b>-</b>'
        body += '<tr><td class="tm"><a href="%s.html">%s</a><small>%s</small></td><td class="n v">%s</td><td class="n hide">%s</td><td class="n hide">%s</td><td class="gl">%s</td></tr>' % (
            oc, esc(short_of(T, oc)), note, wl, o['pt'] if n else '-', ('%d-%d' % (o['sw'], o['sl'])) if n else '-', ''.join(o['chips']))
    body += '</table></div>'

    # 全試合の日程・結果（折りたたみ）
    lst, day = '', None
    for x, home, oc in mine:
        d = datetime.date(x['y'], x['m'], x['d'])
        if d != day:
            if day:
                lst += '</ul>'
            day = d
            lst += '<h3 class="day">%d月%d日(%s)</h3><ul class="games">' % (d.month, d.day, WD[d.weekday()])
        if _done(x) and x.get('id') and os.path.exists(os.path.join(ROOT, 'games', '%s.html' % x['id'])):
            lst += game_li(x, T, '../')
        else:
            hc, ac = short[x['home']], short[x['away']]
            if _done(x):
                hw = 'w' if int(x['hs']) > int(x['as_']) else ''
                aw = '' if hw else 'w'
                mid = '<span class="sc">%s<i>-</i>%s</span>' % (x['hs'], x['as_'])
            else:
                hw = aw = ''
                t = '試合中' if x.get('live') else (x.get('time') or '未定')
                href = x.get('id') and os.path.exists(os.path.join(ROOT, 'games', '%s.html' % x['id']))
                mid = ('<span class="sc tm"><a href="../games/%s.html" title="試合前データ">%s</a></span>' % (x['id'], t)) if href else '<span class="sc tm">%s</span>' % t
            lst += ('<li class="game"><span class="t %s"><a href="../teams/%s.html">%s</a></span>%s'
                    '<span class="t %s"><a href="../teams/%s.html">%s</a></span><small>%s</small></li>') % (
                hw, hc, esc(x['home']), mid, aw, ac, esc(x['away']), esc(x['venue']))
    if day:
        lst += '</ul>'
    body += '<details class="h2h-all"><summary>全%d試合の日程・結果を日付順に見る</summary>%s</details>' % (len(mine), lst)
    body += '</div></section>'
    return body


def short_of(T, code):
    names = [k for k, v in T[0].items() if v == code]
    return min(names, key=len) if names else code


def build(rd, wr, esc, T, data, WD, game_li, today=None, season=None):
    """全チームページの <!--h2h-->…<!--/h2h--> を作り直す。書き換えたページ数を返す"""
    today = today or (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).date()
    games = season or season_games(data, today)
    short, full, league = T
    n = 0
    for p in sorted(glob.glob(os.path.join(ROOT, 'teams', '*.html'))):
        code = os.path.splitext(os.path.basename(p))[0]
        g = league.get(code)
        if not g:
            continue
        rel = 'teams/%s.html' % code
        t = re.sub(r'\n?<!--h2h-->.*?<!--/h2h-->', '', rd(rel), flags=re.S)
        body = section(code, g, games[g], T, esc, WD, game_li)
        if body:
            block = '\n<!--h2h-->' + body + '<!--/h2h-->'
            if '<!--/recent-->' in t:
                t = t.replace('<!--/recent-->', '<!--/recent-->' + block, 1)
            elif '\n<!--rally-->' in t:
                t = t.replace('\n<!--rally-->', block + '\n<!--rally-->', 1)
            elif AD in t:
                t = t.replace(AD, block + AD, 1)
        if wr(rel, t):
            n += 1
    return n
