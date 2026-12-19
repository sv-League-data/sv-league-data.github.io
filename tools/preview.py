"""試合前のプレビューページ（games/<id>.html）。match_build.py から呼ぶ。

これからの試合（14日以内）に、両チームの順位・直近5試合・今季のチームスタッツ・今季の対戦結果・注目選手・
このサイトの予想勝率・勝敗予想の投票数を並べる。試合が終わると同じURLが match_build.py の結果ページに置き換わる。
"""
import datetime
import glob
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def season(rd, rate_fn, pos, P, norm):
    """保存済みの全試合から、チームごとのスタッツと選手ごとの得点・レーティングを集める"""
    team, ply, games = {}, {}, []
    for f in sorted(glob.glob(os.path.join(ROOT, 'games', 'data', '*.json'))):
        det = json.loads(rd(os.path.relpath(f, ROOT)))
        if 'hc' not in det or len(det.get('players', [])) < 2:
            continue
        hs = sum(1 for s in det['sets'] if int(s.split('-')[0]) > int(s.split('-')[1]))
        as_ = len(det['sets']) - hs
        games.append((det['date'], det['hc'], det['ac'], hs, as_, os.path.splitext(os.path.basename(f))[0]))
        for i, c in enumerate((det['hc'], det['ac'])):
            lst = det['players'][i]['list']
            t = team.setdefault(c, {'att': 0, 'ok': 0, 'rcv': 0, 'rg': 0.0, 'blk': 0, 'ace': 0, 'sets': 0, 'gp': 0, 'so': [0, 0], 'br': [0, 0]})
            t['gp'] += 1
            t['ace'] += sum(p.get('ace', 0) for p in lst)
            t['att'] += sum(p.get('att', 0) for p in lst)
            t['ok'] += sum(p.get('att_ok', 0) for p in lst)
            t['rcv'] += sum(p.get('rcv', 0) for p in lst)
            t['rg'] += sum(p.get('rcv_ex', 0) + 0.5 * p.get('rcv_gd', 0) for p in lst)
            t['blk'] += sum(p.get('blk', 0) for p in lst)
            t['sets'] += len(det['sets'])
            ra = (det.get('rally') or {}).get('home' if i == 0 else 'away')
            if ra:
                t['so'][0] += ra[3]; t['so'][1] += ra[2]
                t['br'][0] += ra[1]; t['br'][1] += ra[0]
            won = (hs > as_) if i == 0 else (as_ > hs)
            for p in lst:
                pid = P.get((c, norm(p['name'])))
                v = rate_fn(p, lst, won, pos.get(pid, ''), len(det['sets']))
                if v is None:
                    continue
                e = ply.setdefault((c, norm(p['name'])), {'name': p['name'], 'pid': pid, 'team': c, 'pts': 0, 'vals': []})
                e['pts'] += p.get('att_ok', 0) + p.get('blk', 0) + p.get('ace', 0)
                e['vals'].append(v)
    return team, ply, games


def win_prob(a, b):
    """セット取得率(10-10を足してならす)から、5セットマッチでホームが勝つ確率"""
    la = math.log((a['sw'] + 10) / (a['sl'] + 10))
    lb = math.log((b['sw'] + 10) / (b['sl'] + 10))
    q = 1 / (1 + math.exp(lb - la))
    # 3セット先取: 3-0, 3-1, 3-2 の確率の合計
    return q ** 3 * (1 + 3 * (1 - q) + 6 * (1 - q) ** 2)


def page(x, g, codes, T, st, team, ply, games, votes, recent, H):
    """H: match_build の部品（head, foot, esc, crumbs_ld, jdate, GJ, OG, SITE, SITE_NAME, WD）"""
    esc = H['esc']
    short, full, _ = T
    hc, ac = codes
    hn, an = full.get(hc, x['home']), full.get(ac, x['away'])
    d, jd = H['jdate'](x)
    rel = 'games/%s.html' % x['id']
    S = {s['code']: s for s in st}
    a, b = S.get(hc), S.get(ac)
    p = win_prob(a, b) if a and b else None
    title = '%s vs %s 試合前データ(%d/%d) | SVリーグ%s | %s' % (x['home'], x['away'], d.month, d.day, H['GJ'][g], H['SITE_NAME'])
    desc = 'SVリーグ%s %s %s %s vs %s の試合前データ。両チームの順位、直近5試合、今季のスタッツ比較、対戦成績、注目選手、予想勝率。' % (
        H['GJ'][g], jd, x['label'], hn, an)
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'SportsEvent', 'name': '%s vs %s' % (hn, an), 'sport': 'バレーボール',
         'startDate': d.isoformat() + ('T%s:00+09:00' % x['time'] if x.get('time') else ''),
         'eventStatus': 'https://schema.org/EventScheduled', 'location': {'@type': 'Place', 'name': x['venue']},
         'homeTeam': {'@type': 'SportsTeam', 'name': hn, 'url': H['SITE'] + 'teams/%s.html' % hc},
         'awayTeam': {'@type': 'SportsTeam', 'name': an, 'url': H['SITE'] + 'teams/%s.html' % ac}, 'url': H['SITE'] + rel},
        H['crumbs_ld']([('ホーム', 'index.html'), (H['GJ'][g], g + '.html'), ('%s vs %s' % (x['home'], x['away']), rel)])]}
    out = H['head'](title, desc, rel, H['OG'][g], ld)
    out += '<section class="band"><div class="wrap"><p class="crumb"><a href="../%s.html">%s</a> / 試合前データ</p>\n' % (g, H['GJ'][g])
    out += '<h1>%s vs %s</h1><p>%s ・ %s%s ・ %s</p>\n' % (esc(x['home']), esc(x['away']), jd, (x['time'] + ' ・ ') if x.get('time') else '', esc(x['label']), esc(x['venue']))
    if p is not None:
        out += '<div class="stat-row"><div><small>%s の勝つ確率</small><b>%d%%</b></div><div><small>%s の勝つ確率</small><b>%d%%</b></div>' % (
            esc(x['home']), round(p * 100), esc(x['away']), 100 - round(p * 100))
        if votes and (votes.get('h', 0) + votes.get('a', 0)):
            out += '<div><small>みんなの予想(票)</small><b>%d - %d</b></div>' % (votes.get('h', 0), votes.get('a', 0))
        out += '</div>'
    im = (H.get('impact') or {}).get(x['id'])
    if im and all(v is not None for v in im):
        f = lambda v: '1%未満' if 0 < v < 0.005 else ('99%以上' if 0.995 <= v < 1 else '%d%%' % round(v * 100))
        out += '<p>チャンピオンシップ進出確率：%s は勝てば%s・負ければ%s、%s は勝てば%s・負ければ%s(<a href="../sim.html#odds">進出確率の一覧</a>)。</p>' % (
            esc(x['home']), f(im[0]), f(im[1]), esc(x['away']), f(im[2]), f(im[3]))
    out += '<p><a class="btn y" href="../predict.html">勝敗予想に参加する</a></p></div></section>\n'

    def val(c, k):
        s, t = S.get(c), team.get(c)
        if k == 'rank':
            return '%d位' % s['rank'] if s and s.get('rank') else '-'
        if k == 'wl':
            return '%d勝%d敗' % (s['w'], s['l']) if s else '-'
        if k == 'pt':
            return '%d' % s['pt'] if s else '-'
        if k == 'rec':
            return recent.get(c, '-')
        if not t:
            return '-'
        if k == 'att':
            return '%.1f%%' % (100.0 * t['ok'] / t['att']) if t['att'] else '-'
        if k == 'rcv':
            return '%.1f%%' % (100.0 * t['rg'] / t['rcv']) if t['rcv'] else '-'
        if k == 'blk':
            return '%.2f' % (t['blk'] / t['sets']) if t['sets'] else '-'
        if k == 'so':
            return '%.1f%%' % (100.0 * t['so'][0] / t['so'][1]) if t['so'][1] else '-'
        if k == 'br':
            return '%.1f%%' % (100.0 * t['br'][0] / t['br'][1]) if t['br'][1] else '-'
    rows = [('順位', 'rank'), ('勝敗', 'wl'), ('勝点', 'pt'), ('直近5試合(新しい順)', 'rec'), ('アタック決定率', 'att'),
            ('サーブレシーブ成功率', 'rcv'), ('ブロック(1セット平均)', 'blk'), ('サイドアウト率', 'so'), ('ブレイク率', 'br')]
    out += '<section><div class="wrap"><h2>両チームの比較</h2><p class="lead">順位は%sの順位表(%s)。スタッツはこのサイトに記録がある今季の試合の集計。</p>' % (
        H['GJ'][g], esc(S[hc]['conf']) if a and a.get('conf') else '全体')
    out += '<div class="scroll"><table class="tbl"><tr><th>項目</th><th class="n">%s</th><th class="n">%s</th></tr>' % (esc(x['home']), esc(x['away']))
    for lab, k in rows:
        out += '<tr><td>%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (lab, val(hc, k), val(ac, k))
    out += '</table></div>'
    if p is not None:
        out += '<p class="mute">勝つ確率は、今季のセット取得率をもとにこのサイトが計算した目安です。</p>'
    out += '</div></section>\n'

    h2h = sorted([gm for gm in games if {gm[1], gm[2]} == {hc, ac}], reverse=True)
    out += '<section><div class="wrap"><h2>今季の対戦</h2>'
    if h2h:
        out += '<ul class="games">'
        for dt, h, aw, s1, s2, gid in h2h:
            dd = datetime.date.fromisoformat(dt)
            out += '<li class="game"><span class="t%s"><a href="../teams/%s.html">%s</a></span><span class="sc"><a href="%s.html">%d<i>-</i>%d</a></span><span class="t%s"><a href="../teams/%s.html">%s</a></span><small>%d月%d日(%s)</small></li>' % (
                ' w' if s1 > s2 else '', h, esc(H['name'](h)), gid, s1, s2, ' w' if s2 > s1 else '', aw, esc(H['name'](aw)), dd.month, dd.day, H['WD'][dd.weekday()])
        out += '</ul>'
    else:
        out += '<p class="lead">今季はまだ対戦していません。</p>'
    out += '</div></section>\n'

    out += '<section><div class="wrap"><h2>注目選手</h2><p class="lead">このサイトに記録がある今季の試合での、総得点と平均レーティング(3試合以上、<a href="../best7.html#rating">計算方法</a>)の上位3人。</p><div class="cols">'
    for c, nm in ((hc, x['home']), (ac, x['away'])):
        mine = [e for e in ply.values() if e['team'] == c]
        top = sorted(mine, key=lambda e: -e['pts'])[:3]
        rt = sorted([e for e in mine if len(e['vals']) >= 3], key=lambda e: -sum(e['vals']) / len(e['vals']))[:3]
        out += '<div><h3 class="lg"><a href="../teams/%s.html">%s</a></h3>' % (c, esc(nm))
        out += '<p><b>総得点</b> ' + ' ・ '.join('%s %d' % (link(e, esc), e['pts']) for e in top) + '</p>'
        out += '<p><b>平均評価</b> ' + ' ・ '.join('%s %.1f' % (link(e, esc), sum(e['vals']) / len(e['vals'])) for e in rt) + '</p></div>'
    out += '</div></div></section>\n'
    return out + H['foot']()


def link(e, esc):
    nm = esc(e['name'].replace(' ', ''))
    return '<a href="../players/%s.html">%s</a>' % (e['pid'], nm) if e['pid'] else nm


UP = re.compile(r'(<li class="game"><span class="t[^"]*"><a href="((?:\.\./)?)teams/(\w+)\.html">[^<]*</a></span><span class="sc tm">)([^<]*)(</span><span class="t[^"]*"><a href="(?:\.\./)?teams/(\w+)\.html">)')
DAY = re.compile(r'<h3 class="day">(\d+)月(\d+)日')


def link_upcoming(rd, wr, by_key):
    """男子・女子・トップ・チームページの「次の試合」の時刻を、プレビューページへのリンクにする（日付は直前の見出しから読む）"""
    n = 0
    files = ['index.html', 'men.html', 'women.html'] + ['teams/' + os.path.basename(p) for p in glob.glob(os.path.join(ROOT, 'teams', '*.html'))]
    for f in files:
        t = rd(f)
        out, pos, day = [], 0, None
        for m in re.finditer(r'%s|%s' % (DAY.pattern, UP.pattern), t):
            if m.group(0).startswith('<h3'):
                day = (int(m.group(1)), int(m.group(2)))
                continue
            gid = by_key.get((day, m.group(5), m.group(8))) if day else None
            if not gid:
                continue
            out.append(t[pos:m.start()])
            out.append('%s<a href="%sgames/%s.html" title="試合前データ">%s</a>%s' % (m.group(3), m.group(4), gid, m.group(6), m.group(7)))
            pos = m.end()
        if out:
            out.append(t[pos:])
            if wr(f, ''.join(out)):
                n += 1
    return n


AXES = [('アタック決定率', lambda t: t['ok'] / t['att'] if t['att'] else None, '%.1f%%', 100),
        ('ブロック', lambda t: t['blk'] / t['sets'] if t['sets'] else None, '%.2f/セット', 1),
        ('サーブ得点', lambda t: t['ace'] / t['sets'] if t['sets'] else None, '%.2f/セット', 1),
        ('サーブレシーブ', lambda t: t['rg'] / t['rcv'] if t['rcv'] else None, '%.1f%%', 100),
        ('サイドアウト率', lambda t: t['so'][0] / t['so'][1] if t['so'][1] else None, '%.1f%%', 100),
        ('ブレイク率', lambda t: t['br'][0] / t['br'][1] if t['br'][1] else None, '%.1f%%', 100)]


def radar_svg(dev, label):
    """偏差値(20〜80)の6角形レーダー。中心=20、外周=80、点線=50"""
    import math as m
    cx, cy, R = 200, 140, 95
    n = len(dev)

    def pt(i, v):
        a = -m.pi / 2 + 2 * m.pi * i / n
        r = R * (v - 20) / 60.0
        return cx + r * m.cos(a), cy + r * m.sin(a)
    svg = '<svg viewBox="0 0 400 280" width="100%%" style="max-width:420px;display:block;margin:0 auto" role="img" aria-label="%s">' % label
    for lv, dash in ((80, ''), (50, ' stroke-dasharray="4 4"')):
        svg += '<polygon points="%s" fill="none" stroke="#bbb"%s/>' % (' '.join('%.1f,%.1f' % pt(i, lv) for i in range(n)), dash)
    for i in range(n):
        x, y = pt(i, 80)
        svg += '<line x1="%d" y1="%d" x2="%.1f" y2="%.1f" stroke="#ddd"/>' % (cx, cy, x, y)
    svg += '<polygon points="%s" fill="rgba(201,168,92,.45)" stroke="#a8862e" stroke-width="2"/>' % ' '.join('%.1f,%.1f' % pt(i, max(20, min(80, d))) for i, (_, d) in enumerate(dev))
    for i, (lab, d) in enumerate(dev):
        x, y = pt(i, 93)
        anchor = 'middle' if abs(x - cx) < 10 else ('start' if x > cx else 'end')
        svg += '<text x="%.1f" y="%.1f" font-size="12" text-anchor="%s" font-weight="700">%s</text>' % (x, y + 4, anchor, lab)
    return svg + '</svg>'


def team_style(rd, wr, T, team):
    """チームページに「チームの特徴」（6項目の偏差値レーダー、<!--style-->…<!--/style-->）を入れる。男女別に偏差値を出す"""
    short, full, league = T
    n = 0
    for g in ('men', 'women'):
        codes = [c for c in team if league.get(c) == g and team[c]['gp'] >= 3]
        vals = {c: [f(team[c]) for _, f, _, _ in AXES] for c in codes}
        stats = []
        for k in range(len(AXES)):
            xs = [vals[c][k] for c in codes if vals[c][k] is not None]
            mu = sum(xs) / len(xs) if xs else 0
            sd = (sum((v - mu) ** 2 for v in xs) / len(xs)) ** 0.5 if xs else 0
            stats.append((mu, sd))
        for c in codes:
            rel = 'teams/%s.html' % c
            if not os.path.exists(os.path.join(ROOT, rel)):
                continue
            t = re.sub(r'\n?<!--style-->.*?<!--/style-->', '', rd(rel), flags=re.S)
            dev, rows = [], ''
            for k, (lab, _, fmt, mul) in enumerate(AXES):
                v = vals[c][k]
                mu, sd = stats[k]
                d = 50 + 10 * (v - mu) / sd if v is not None and sd else 50
                rk = 1 + sum(1 for o in codes if vals[o][k] is not None and v is not None and vals[o][k] > v)
                dev.append((lab, d))
                rows += '<tr><td>%s</td><td class="n">%s</td><td class="n v"><b>%d</b></td><td class="n">%d位</td></tr>' % (
                    lab, (fmt % (v * mul)) if v is not None else '-', round(d), rk)
            best = max(dev, key=lambda z: z[1])[0]
            nm = full.get(c, c)
            body = ('<section><div class="wrap"><h2>チームの特徴</h2><p class="lead">このサイトに記録がある今季%d試合から、6項目をリーグ内の偏差値(平均50)にしました。%sの一番の強みは%s。</p>' % (team[c]['gp'], nm, best) +
                    radar_svg(dev, '%sの特徴' % nm) +
                    '<div class="scroll"><table class="tbl"><tr><th>項目</th><th class="n">数値</th><th class="n">偏差値</th><th class="n">順位</th></tr>' + rows + '</table></div>'
                    '<p class="mute">点線が平均(50)、外側ほど得意。サイドアウト率・ブレイク率は公式ライブスコアの1点ごとの記録から集計。</p></div></section>')
            block = '\n<!--style-->' + body + '<!--/style-->'
            k = '\n<!--recent-->' if '\n<!--recent-->' in t else '\n\n<aside class="ad" aria-label="広告"></aside>'
            if k not in t:
                continue
            t = t.replace(k, block + k, 1)
            if wr(rel, t):
                n += 1
    return n
