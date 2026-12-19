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
            t = team.setdefault(c, {'att': 0, 'ok': 0, 'rcv': 0, 'rg': 0.0, 'blk': 0, 'sets': 0, 'so': [0, 0], 'br': [0, 0]})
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
