#!/usr/bin/env python3
"""試合ごとの結果ページを作る（何度実行しても同じ結果）。

    python3 tools/match_build.py /tmp/svd/data.json

- data.json の終了した試合について、公式の試合詳細（www.svleague.jp/match/detail/<id>/）から
  セットスコア・チーム記録・個人記録を取り、games/data/<id>.json に保存する
- 保存済みの試合も公式の記録と照合し、訂正があれば取り直す（recheck。14日以内の試合は毎回、それより前は14日に1回）
- games/<id>.html … 試合ページ（セットスコア、チーム記録、両チームの得点上位、ハイライト動画）
- men-results.html / women-results.html … 今シーズンの全結果の一覧
- 男子・女子・トップ・チームページの結果のスコアを試合ページへのリンクにする
  （update.py が毎回作り直すので、update.py の最後から毎回呼ばれる）
- sitemap.xml に試合ページと一覧ページを足す
"""
import datetime
import glob
import html
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I でも同じフォルダの rating.py を読む
import rating as RT  # noqa: E402
import preview as PV  # noqa: E402
import extras as EX  # noqa: E402
import h2h as H2  # noqa: E402
import asset_version as AV  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://svdataleague.com/'
SITE_NAME = 'SVリーグ ファンデータ'
B = 'https://www.svleague.jp'
GJ = {'men': '男子', 'women': '女子'}
WD = '月火水木金土日'
OG = {'men': 'ogp/men.png', 'women': 'ogp/women.png'}


def rd(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f:
        return f.read()


def wr(p, t):
    full = os.path.join(ROOT, p)
    old = None
    if os.path.exists(full):
        with open(full, encoding='utf-8') as f:
            old = f.read()
    if old == t:
        return False
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as f:
        f.write(t)
    print('wrote', p)
    return True


def esc(s):
    return html.escape(str(s), quote=True)


def text_of(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', s))).strip()


def norm(s):
    return re.sub(r'[\s・･.．=＝\u3000]', '', s)


def get(url):
    for i in range(3):
        r = subprocess.run(['curl', '-sL', '--max-time', '60', url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout.decode('utf-8', 'replace')
        time.sleep(2)
    raise RuntimeError('fetch failed: ' + url)


# ---------- teams & players on this site ----------
def team_maps():
    short, full, league = {}, {}, {}
    for g in ('men', 'women'):
        for c, s in re.findall(r'<a href="teams/(\w+)\.html">([^<]+)</a>', rd(g + '.html')):
            short.setdefault(html.unescape(s), c)
            league[c] = g
    # 直近・次の試合欄に出ていないチームは略称が拾えないので、predict/games.json の略称で補う
    try:
        for x in json.loads(rd('predict/games.json'))['games']:
            short.setdefault(x['hn'], x['h'])
            short.setdefault(x['an'], x['a'])
    except FileNotFoundError:
        pass
    for p in glob.glob(os.path.join(ROOT, 'teams', '*.html')):
        c = os.path.splitext(os.path.basename(p))[0]
        m = re.search(r'<h1>(.*?)</h1>', rd('teams/%s.html' % c), re.S)
        full[c] = text_of(m.group(1)) if m else c
    return short, full, league


def player_index():
    idx = {}
    prof = json.loads(rd('tools/player_profiles.json'))
    for p in glob.glob(os.path.join(ROOT, 'players', '*.html')):
        t = rd(os.path.relpath(p, ROOT))
        m = re.search(r'<h1>(.*?)</h1>', t, re.S)
        c = re.search(r'class="crumb">.*?<a href="\.\./teams/(\w+)\.html">', t)
        if m and c:
            name = text_of(re.sub(r'<span class="tag[^"]*">.*?</span>', '', m.group(1)))
            pid = os.path.splitext(os.path.basename(p))[0]
            idx[(c.group(1), norm(name))] = pid
            if prof.get(pid, {}).get('official'):  # 公式記録での名前が名鑑と違う選手
                idx[(c.group(1), norm(prof[pid]['official']))] = pid
    return idx


# ---------- official detail page ----------
def rows(table):
    body = table.split('<tbody>', 1)[-1]
    out = []
    for tr in re.findall(r'<tr>(.*?)</tr>', body, re.S):
        cells = re.findall(r'<t([dh])([^>]*)>(.*?)</t[dh]>', tr, re.S)
        out.append([(('set' in a), text_of(v)) for _, a, v in cells])
    return out


def num(s):
    try:
        return float(s) if '.' in s else int(s)
    except ValueError:
        return 0


def parse_detail(src):
    d = {}
    m = re.search(r'<div class="date"><em>([\d.]+)</em>\((.)\)<em>([\d:]*)</em>', src)
    d['time'] = m.group(3) if m else ''
    sc = re.search(r'<div class="score">\s*<strong>(\d+)</strong>\s*<ul class="reset">(.*?)</ul>\s*<strong>(\d+)</strong>', src, re.S)
    d['sets'] = re.findall(r'<li>(\d+-\d+)</li>', sc.group(2)) if sc else []
    hl = re.search(r'<a href="(https://www\.youtube\.com/[^"]+)"[^>]*>Highlights</a>', src)
    d['highlight'] = hl.group(1) if hl else ''
    tt = re.search(r'<table class="team">(.*?)</table>', src, re.S)
    d['team'] = []
    if tt:
        for tr in re.findall(r'<tr>\s*<td>(.*?)</td>\s*<th>(.*?)</th>\s*<td>(.*?)</td>\s*</tr>', tt.group(1), re.S):
            d['team'].append([text_of(tr[1]), text_of(tr[0]), text_of(tr[2])])
    d['players'] = []
    for dt, dd in re.findall(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>', src.split('<dl class="player', 1)[-1], re.S):
        tables = re.findall(r'<table>.*?</table>', dd, re.S)
        if len(tables) < 4:
            continue
        team = text_of(dt)
        ps = {}

        def each(t):
            for r in rows(t):
                sets = [v for isset, v in r if isset]
                vals = [v for isset, v in r if not isset]
                if len(vals) < 2:
                    continue
                key = vals[0] + ' ' + vals[1]
                p = ps.setdefault(key, {'no': vals[0], 'name': vals[1], 'sets': sum(1 for s in sets if s)})
                yield p, vals[2:]
        for p, v in each(tables[0]):
            p['att'], p['att_ok'], p['att_err'] = num(v[0]), num(v[1]), num(v[2])
        for p, v in each(tables[1]):
            p['blk'] = num(v[0])
        for p, v in each(tables[2]):
            p['srv'], p['ace'], p['srv_err'] = num(v[0]), num(v[1]), num(v[2])
            p['srv_eff'] = num(v[3]) if len(v) > 3 else 0
        for p, v in each(tables[3]):
            p['rcv'], p['rcv_ex'], p['rcv_gd'], p['rcv_err'] = num(v[0]), num(v[1]), num(v[2]), num(v[3])
        d['players'].append({'team': team, 'list': list(ps.values())})
    return d


# ---------- page ----------
def head(title, desc, rel, og, ld, prefix='../'):
    url = SITE + rel
    js = json.dumps(ld, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return '''<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="google-adsense-account" content="ca-pub-6685902407461823">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(t)s</title>
<meta name="description" content="%(d)s">
<link rel="canonical" href="%(u)s">
<meta property="og:type" content="website"><meta property="og:title" content="%(t)s">
<meta property="og:description" content="%(d)s"><meta property="og:url" content="%(u)s">
<meta property="og:site_name" content="%(s)s"><meta name="twitter:card" content="summary_large_image">
<meta property="og:image" content="%(site)s%(og)s"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Dela+Gothic+One&family=Noto+Sans+JP:wght@400;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="%(p)sstyle.css?v=%(cv)s">
<!--ld--><script type="application/ld+json">%(ld)s</script><!--/ld-->
<script src="/site.js" defer></script>
</head>
<body>
<header class="top"><div class="wrap"><a class="logo" href="%(p)sindex.html">SV<span>DATA</span></a><nav class="scroll" aria-label="メニュー"><a href="%(p)sindex.html">ホーム</a><a href="%(p)smen.html">男子</a><a href="%(p)swomen.html">女子</a><a href="%(p)smen-stats.html">男子スタッツ</a><a href="%(p)swomen-stats.html">女子スタッツ</a><a href="%(p)splayers.html">選手名鑑</a><a href="%(p)spredict.html">勝敗予想</a><a href="%(p)stickets.html">観戦・チケット</a></nav></div></header>
<main>
''' % {'t': esc(title), 'd': esc(desc), 'u': url, 's': SITE_NAME, 'site': SITE, 'og': og, 'p': prefix, 'ld': js, 'cv': AV.ver('style.css')}


def foot(prefix='../'):
    today = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
    return '''
<aside class="ad" aria-label="広告"></aside>
</main>
<footer><div class="wrap">
<p class="logo">SV<span>DATA</span></p>
<p>非公式のファンサイトです。SV.LEAGUE・各クラブとは関係ありません。データは%d月%d日時点の公開記録をもとに集計しています。最新・正式な記録は<a href="https://www.svleague.jp/" rel="noopener">SV.LEAGUE公式サイト</a>で確認してください。</p>
<p><a href="%sabout.html">このサイトについて</a> ・ <a href="%sprivacy.html">プライバシーポリシー</a> ・ <a href="%scontact.html">お問い合わせ</a></p>
</div></footer>
</body>
</html>
''' % (today.month, today.day, prefix, prefix, prefix)


def crumbs_ld(items):
    return {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + u} for i, (n, u) in enumerate(items)]}


def jdate(x):
    d = datetime.date(x['y'], x['m'], x['d'])
    return d, '%d年%d月%d日(%s)' % (d.year, d.month, d.day, WD[d.weekday()])


def game_image(g, x, det, T):
    """ogp/games/<id>.png（スコア入りの共有画像）。一度だけ作る（セットスコアが訂正されたときは recheck が消して作り直す）。作れなければ None"""
    rel = 'ogp/games/%s.png' % x['id']
    if os.path.exists(os.path.join(ROOT, rel)):
        return rel
    try:
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import seo_build as sb
        from PIL import Image, ImageDraw
    except Exception as e:
        print('game image skipped:', e)
        return None
    d0, jd = jdate(x)
    W, H = sb.W, sb.H
    im = Image.new('RGB', (W, H), sb.BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=sb.GOLD)
    d.text((64, 50), 'SV', font=sb.F(56, num=True), fill=sb.INK)
    xx = 64 + d.textlength('SV', font=sb.F(56, num=True)) + 6
    d.text((xx, 50), 'DATA', font=sb.F(56, num=True), fill=sb.GOLD)
    d.text((W - 64, 66), 'SVリーグ%s 試合結果' % GJ[g], font=sb.F(30, 700), fill=sb.MUTE, anchor='ra')
    hs, as_ = int(x['hs']), int(x['as_'])
    cy = 300
    d.text((W // 2, cy), '%d - %d' % (hs, as_), font=sb.F(150, num=True), fill=sb.GOLD2, anchor='mm')
    for name, sx, win in ((x['home'], W // 4 - 20, hs > as_), (x['away'], W * 3 // 4 + 20, as_ > hs)):
        f = sb.fit(d, name, 330, 64)
        d.text((sx, cy), name, font=f, fill=sb.INK if win else sb.MUTE, anchor='mm')
        if win:
            d.text((sx, cy + 62), 'WIN', font=sb.F(34, num=True), fill=sb.GOLD, anchor='mm')
    sets = '   '.join(det['sets'])
    d.text((W // 2, cy + 130), sets, font=sb.fit(d, sets, W - 128, 40, 700), fill=sb.INK, anchor='mm')
    sub = '%s ・ %s' % (jd, x['venue'])
    d.text((W // 2, cy + 190), sub, font=sb.fit(d, sub, W - 128, 28, 400), fill=sb.MUTE, anchor='mm')
    d.line([64, H - 92, W - 64, H - 92], fill=sb.LINE, width=2)
    d.text((64, H - 70), SITE.replace('https://', '').rstrip('/'), font=sb.F(30, 700), fill=sb.GOLD2)
    d.text((W - 64, H - 64), '非公式ファンサイト｜データ：SV.LEAGUE公式記録より', font=sb.F(22, 400), fill=sb.MUTE, anchor='ra')
    os.makedirs(os.path.join(ROOT, 'ogp', 'games'), exist_ok=True)
    im.quantize(64, method=Image.Quantize.MEDIANCUT).save(os.path.join(ROOT, rel))
    print('wrote', rel)
    return rel


def game_page(g, x, det, T, P):
    short, full, _ = T
    hc, ac = short[x['home']], short[x['away']]
    H, A = full.get(hc, x['home']), full.get(ac, x['away'])
    hs, as_ = int(x['hs']), int(x['as_'])
    d, jd = jdate(x)
    win = H if hs > as_ else A
    rel = 'games/%s.html' % x['id']
    title = '%s %d-%d %s 試合結果(%d/%d) | SVリーグ%s | %s' % (x['home'], hs, as_, x['away'], d.month, d.day, GJ[g], SITE_NAME)
    tops = []
    for side in det['players']:
        if side['list']:
            b = max(side['list'], key=lambda p: p.get('att_ok', 0) + p.get('blk', 0) + p.get('ace', 0))
            tops.append('%s%d点' % (b['name'].replace(' ', ''), b.get('att_ok', 0) + b.get('blk', 0) + b.get('ace', 0)))
    desc = 'SVリーグ%s 2026-27 %s %s。%s %d-%d %s、%sの勝利。セットスコア %s。%s' % (
        GJ[g], jd, x['label'], H, hs, as_, A, win, ' / '.join(det['sets']),
        ('チーム最多得点は' + '、'.join(tops) + '。') if tops else '')
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'SportsEvent', 'name': '%s vs %s' % (H, A), 'sport': 'バレーボール',
         'startDate': d.isoformat() + ('T%s:00+09:00' % det['time'] if det.get('time') else ''),
         'eventStatus': 'https://schema.org/EventScheduled',
         'location': {'@type': 'Place', 'name': x['venue']},
         'homeTeam': {'@type': 'SportsTeam', 'name': H, 'url': SITE + 'teams/%s.html' % hc},
         'awayTeam': {'@type': 'SportsTeam', 'name': A, 'url': SITE + 'teams/%s.html' % ac},
         'url': SITE + rel},
        crumbs_ld([('ホーム', 'index.html'), (GJ[g], g + '.html'), ('試合結果一覧', g + '-results.html'), ('%s vs %s' % (x['home'], x['away']), rel)])]}
    out = head(title, desc, rel, game_image(g, x, det, T) or OG[g], ld)
    out += '<section class="band"><div class="wrap"><p class="crumb"><a href="../%s.html">%s</a> / <a href="../%s-results.html">試合結果一覧</a></p>\n' % (g, GJ[g], g)
    out += '<h1>%s %d-%d %s</h1><p>%s ・ %s%s ・ %s</p>\n' % (
        esc(x['home']), hs, as_, esc(x['away']), jd, (det['time'] + ' ・ ') if det.get('time') else '', esc(x['label']), esc(x['venue']))
    out += '<div class="stat-row">' + ''.join('<div><small>第%dセット</small><b>%s</b></div>' % (i + 1, s) for i, s in enumerate(det['sets'])) + '</div></div></section>\n'
    # team stats
    out += '<section><div class="wrap"><h2>チーム記録</h2><p class="lead"><a href="../teams/%s.html">%s</a>の勝利。得点の内訳。</p>' % (hc if hs > as_ else ac, esc(win))
    out += '<div class="scroll"><table class="tbl"><tr><th>項目</th><th class="n">%s</th><th class="n">%s</th></tr>' % (esc(x['home']), esc(x['away']))
    for k, a, b in det['team']:
        out += '<tr><td>%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (esc(k), esc(a), esc(b))
    out += '</table></div>'
    out += rally_table(x, det)
    if det.get('highlight'):
        out += '<aside class="watch"><p>この試合のハイライト動画(公式YouTube)</p><a class="btn" href="%s" rel="noopener">ハイライトを見る</a></aside>' % esc(det['highlight'])
    out += '</div></section>\n'
    # players
    codes = [hc, ac]
    for i, side in enumerate(det['players'][:2]):
        code = codes[i] if i < 2 else ''
        lst = [p for p in side['list'] if p.get('sets')]
        lst.sort(key=lambda p: (-(p.get('att_ok', 0) + p.get('blk', 0) + p.get('ace', 0)), -p.get('att', 0)))
        out += ('<section><div class="wrap"><h2>%s の個人記録</h2><p class="lead">出場した選手を得点順に。得点=アタック決定+ブロック+サービスエース。評価=このサイト独自の10点満点の採点(<a href="../best7.html#rating">計算方法</a>)。'
                'サーブ効果率=(エース×100+効果×25−ミス×25)÷打数(公式と同じ式)。レセプション=成功(優+良)の本数/受けた本数。</p>') % esc(side['team'])
        out += '<div class="scroll"><table class="tbl pl"><tr><th>選手</th><th class="n">得点</th><th class="n">評価</th><th class="n">アタック</th><th class="n hide">決定率</th><th class="n">ブロック</th><th class="n hide">エース</th><th class="n">サーブ効果率<small class="cnt">○本中 エース・効果・ミス</small></th><th class="n">レセプション</th></tr>'
        won = (hs > as_) if i == 0 else (as_ > hs)
        for p in lst:
            pts = p.get('att_ok', 0) + p.get('blk', 0) + p.get('ace', 0)
            pid = P.get((code, norm(p['name'])))
            nm = esc(p['name'].replace(' ', ''))
            nm = '<a href="../players/%s.html">%s</a>' % (pid, nm) if pid else nm
            att = '%d/%d' % (p.get('att_ok', 0), p.get('att', 0)) if p.get('att') else '-'
            rate = '%.1f%%' % (100.0 * p['att_ok'] / p['att']) if p.get('att') else '-'
            seff = serve_eff([p])
            seff = '%.1f%%' % seff if seff is not None else '-'
            if seff != '-':
                seff += '<small class="cnt">%d本中 %d・%d・%d</small>' % (p['srv'], p.get('ace', 0), p.get('srv_eff', 0), p.get('srv_err', 0))
            rcv = '%d/%d' % (p.get('rcv_ex', 0) + p.get('rcv_gd', 0), p['rcv']) if p.get('rcv') else '-'
            rv = RT.rate(p, side['list'], won, pos_map().get(pid, ''), len(det['sets']))
            out += '<tr><td class="tm"><small>#%s</small>%s</td><td class="n v"><b>%d</b></td><td class="n">%s</td><td class="n">%s</td><td class="n hide">%s</td><td class="n">%d</td><td class="n hide">%d</td><td class="n">%s</td><td class="n">%s</td></tr>' % (
                esc(p['no']), nm, pts, ('<b>%.1f</b>' % rv) if rv is not None and rv >= 7.5 else ('%.1f' % rv if rv is not None else '-'), att, rate, p.get('blk', 0), p.get('ace', 0), seff, rcv)
        out += '</table></div></div></section>\n'
    out += '<section><div class="wrap"><p class="src">出典: <a href="%s/match/detail/%s/" rel="noopener">SV.LEAGUE公式 試合詳細</a></p></div></section>' % (B, x['id'])
    return out + foot()


_POS = None


def pos_map():
    global _POS
    if _POS is None:
        _POS = RT.positions()
    return _POS


def best7_page(T, P):
    """best7.html（今週のベスト6）。男女それぞれ、結果が出ている最新の週と、その前の週まで（最大8週）"""
    short, full, league = T
    W = RT.weekly(P, norm, pos_map())
    rel = 'best7.html'
    title = 'SVリーグ 今週のベスト6(選手レーティング) | %s' % SITE_NAME
    desc = 'SVリーグ男子・女子の今週のベスト6。試合ごとの個人記録から10点満点で採点し、ポジションごとに平均の高い選手を選出。毎日更新。'
    ld = {'@context': 'https://schema.org', '@graph': [crumbs_ld([('ホーム', 'index.html'), ('今週のベスト6', rel)])]}
    out = head(title, desc, rel, 'ogp/site.png', ld, prefix='')
    out += ('<section class="band"><div class="wrap"><h1>今週のベスト6</h1><p>試合ごとの個人記録から選手を10点満点で採点し、'
            'その週の平均が高い選手をポジションごとに選びました(セッター1・アウトサイドヒッター2・ミドルブロッカー2・オポジット1の6人に、リベロ1人を加えています)。途中出場などでプレーが極端に少ない選手は選びません(出場1試合あたり、アウトサイド・オポジットは打数8本、ミドルは打数4本、リベロはサーブレシーブ8本、セッターは2セット出場が目安)。</p></div></section>\n')

    def table(rows):
        h = '<div class="scroll"><table class="tbl"><tr><th>ポジション</th><th>選手</th><th class="n">評価</th><th class="n hide">試合</th></tr>'
        for label, e, avg in rows:
            nm = esc(e['name'].replace(' ', ''))
            nm = '<a href="players/%s.html">%s</a>' % (e['pid'], nm) if e['pid'] else nm
            h += '<tr><td>%s</td><td class="tm">%s<small><a href="teams/%s.html">%s</a></small></td><td class="n v"><b>%.1f</b></td><td class="n hide">%d</td></tr>' % (
                label, nm, e['team'], esc(full.get(e['team'], e['team'])), avg, len(e['vals']))
        return h + '</table></div>'

    for g in ('men', 'women'):
        weeks = sorted(W.get(g, {}), reverse=True)
        if not weeks:
            continue
        mon = weeks[0]
        sun = mon + datetime.timedelta(days=6)
        allp = sorted(RT.best7(W[g][mon]), key=lambda r: -r[2])  # 週間MVPはベスト6(＋リベロ)の中の最高評価
        mvp = allp[0][1]
        out += '<section id="%s"><div class="wrap"><h2>%s %d/%d〜%d/%d</h2>' % (g, GJ[g], mon.month, mon.day, sun.month, sun.day)
        out += '<p class="lead">週間MVPは%s(%s)の%.1f。</p>' % (esc(mvp['name'].replace(' ', '')), esc(short_name(T, mvp['team'])), sum(mvp['vals']) / len(mvp['vals']))
        out += table(RT.best7(W[g][mon]))
        for old in weeks[1:8]:
            s2 = old + datetime.timedelta(days=6)
            out += '<details class="gst"><summary>%d/%d〜%d/%d のベスト6</summary>%s</details>' % (old.month, old.day, s2.month, s2.day, table(RT.best7(W[g][old])))
        out += '</div></section>\n'
    out += ('<section id="rating"><div class="wrap"><h2>評価(レーティング)の計算方法</h2><p class="lead">公式の試合記録だけから計算するこのサイト独自の採点です。6.0を基準に、プレーごとに足し引きします。</p>'
            '<ul><li>アタック: 決定 +0.08、ミス(被ブロック含む) −0.10。5本以上打った選手は、効果率((決定−ミス)÷打数)が30%より高いほど加点</li>'
            '<li>ブロック・サービスエース: 1本 +0.18。サーブミス: 1本 −0.05</li>'
            '<li>サーブレシーブ: Aパス +0.02、ミス −0.12。8本以上受けた選手は、成功率が35%より高いほど加点</li>'
            '<li>セッター: トスの記録が公式にないため、出場したセットの割合に応じてチームのアタック効果率で加減点</li>'
            '<li>勝ったチームの選手は +0.3。4.0〜10.0の間に収めます</li></ul>'
            '<p class="mute">ディグ(スパイクレシーブ)など公式記録にないプレーは入りません。ポジションは選手名鑑の登録をもとにしています。</p></div></section>')
    wr(rel, out + foot(prefix=''))
    return rel


def previews(data, T, P):
    """これからの試合（14日以内）のプレビューページ games/<id>.html を作り、各ページの「次の試合」の時刻からリンクする"""
    short, full, _ = T
    today = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)).date()
    team, ply, games = PV.season(rd, RT.rate, pos_map(), P, norm)
    votes = {}
    try:
        for v in json.loads(rd('predict/games.json')).get('games', []):
            votes[v['id']] = v.get('votes')
    except Exception:
        pass
    H = {'head': head, 'foot': foot, 'esc': esc, 'crumbs_ld': crumbs_ld, 'jdate': jdate, 'GJ': GJ, 'OG': OG,
         'SITE': SITE, 'SITE_NAME': SITE_NAME, 'WD': WD, 'name': lambda c: short_name(T, c)}
    rels, by_key = [], {}
    # 残り試合のシミュレーション（勝てば/負ければのCS進出確率）と、サイトの予想の記録
    st_all = {g: [{'code': short.get(s['team'], ''), 'conf': s.get('conf', ''), 'gp': s['gp'], 'w': s['w'], 'l': s['l'], 'pt': s['pt'], 'sw': s['sw'], 'sl': s['sl']}
                  for s in data[g]['standings'] if short.get(s['team'])] for g in ('men', 'women')}
    done_ids = set(x['id'] for g in ('men', 'women') for x in data[g]['games'] if x.get('hs') and x.get('id'))
    up, soon = {}, set()  # soon: 翌日までの試合。サイトの予想はこの時点の数字で固定する
    for v in json.loads(rd('predict/games.json')).get('games', []) if os.path.exists(os.path.join(ROOT, 'predict/games.json')) else []:
        if not v.get('res') and v.get('hs') == '' and v['id'] not in done_ids:
            up.setdefault(v['g'], []).append((v['id'], v['h'], v['a']))
            if v.get('date', '') <= (today + datetime.timedelta(days=1)).isoformat():
                soon.add(v['id'])
    _, impact = EX.cs_sim(st_all, up)
    H['impact'] = impact
    probs = {}
    for g in ('men', 'women'):
        S = {r['code']: r for r in st_all[g]}
        for gid, h, a in up.get(g, []):
            if h in S and a in S and gid in soon:
                probs[gid] = PV.win_prob(S[h], S[a])
    model = EX.model_log(rd, wr, probs)
    done = {}
    for g in ('men', 'women'):
        for x in data[g]['games']:
            if x.get('hs') and x.get('as_') and x.get('id'):
                done[x['id']] = 'h' if int(x['hs']) > int(x['as_']) else 'a'
    EX.predict_scores(rd, wr, model, done)
    for g in ('men', 'women'):
        st = [dict(s, code=short.get(s['team'], '')) for s in data[g]['standings']]
        recent = {}
        for c in set(short.values()):
            mine = sorted([gm for gm in games if c in (gm[1], gm[2])], reverse=True)[:5]
            recent[c] = ''.join('○' if (gm[3] > gm[4]) == (gm[1] == c) else '●' for gm in mine) or '-'
        for x in data[g]['games']:
            if x.get('hs') or x.get('live') or not x.get('id') or x['home'] not in short or x['away'] not in short:
                continue
            d, _ = jdate(x)
            if not (today <= d <= today + datetime.timedelta(days=14)):
                continue
            codes = (short[x['home']], short[x['away']])
            wr('games/%s.html' % x['id'], PV.page(x, g, codes, T, st, team, ply, games, votes.get(x['id']), recent, H))
            rels.append('games/%s.html' % x['id'])
            by_key[((d.month, d.day), codes[0], codes[1])] = x['id']
    PV.team_style(rd, wr, T, team)
    n = PV.link_upcoming(rd, wr, by_key)
    print('preview: %d pages, linked on %d pages' % (len(rels), n))
    return rels


def extras_run(T, P):
    """選手ページの試合ごとの成績と、もっとランキング（men-more.html / women-more.html）"""
    short, full, league = T
    pos = pos_map()
    ply_games, stats, gp = {}, {}, {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'games', 'data', '*.json'))):
        det = json.loads(rd(os.path.relpath(f, ROOT)))
        if 'hc' not in det or len(det.get('players', [])) < 2:
            continue
        gid = os.path.splitext(os.path.basename(f))[0]
        hs = sum(1 for x in det['sets'] if int(x.split('-')[0]) > int(x.split('-')[1]))
        as_ = len(det['sets']) - hs
        d = datetime.date.fromisoformat(det['date'])
        codes = (det['hc'], det['ac'])
        for i in range(2):
            gp[codes[i]] = gp.get(codes[i], 0) + 1
            lst = det['players'][i]['list']
            won = (hs > as_) if i == 0 else (as_ > hs)
            me, op = (hs, as_) if i == 0 else (as_, hs)
            for p in lst:
                if not p.get('sets'):
                    continue
                pid = P.get((codes[i], norm(p['name'])))
                v = RT.rate(p, lst, won, pos.get(pid, ''), len(det['sets']))
                pts = p.get('att_ok', 0) + p.get('blk', 0) + p.get('ace', 0)
                if pid:
                    ply_games.setdefault(pid, []).append((d, gid, ('vs ' if i == 0 else '@ ') + short_name(T, codes[1 - i]), '', '○' if won else '●', '%d-%d' % (me, op),
                                                          pts, p.get('att', 0), p.get('att_ok', 0), p.get('att_err', 0), p.get('blk', 0), p.get('ace', 0), v))
                k = pid or (codes[i], norm(p['name']))
                e = stats.setdefault(det['g'], {}).setdefault(k, {'name': p['name'], 'pid': pid, 'team': codes[i], 'games': 0, 'sets': 0, 'pts': 0,
                                                                  'att': 0, 'ok': 0, 'err': 0, 'blk': 0, 'ace': 0, 'rcv': 0, 'vals': []})
                e['games'] += 1
                e['sets'] += p['sets']
                e['pts'] += pts
                e['att'] += p.get('att', 0); e['ok'] += p.get('att_ok', 0); e['err'] += p.get('att_err', 0)
                e['blk'] += p.get('blk', 0); e['ace'] += p.get('ace', 0); e['rcv'] += p.get('rcv', 0)
                if v is not None:
                    e['vals'].append(v)
    EX.player_games(rd, wr, esc, ply_games, WD)
    for g in ('men', 'women'):  # スタッツページの見出しの下に「もっとランキング」へのリンク（update.py が作り直しても付け直す）
        t = rd(g + '-stats.html')
        if 'href="%s-more.html"' % g not in t:
            t2 = re.sub(r'(<section class="band"><div class="wrap"><h1>[^<]*</h1><p>[^<]*</p>)', r'\1<p><a class="more" href="%s-more.html">1セットあたりの得点・アタック効果率などのランキング</a></p>' % g, t, count=1)
            if t2 != t:
                wr(g + '-stats.html', t2)
    return EX.more_rankings(wr, head, foot, esc, crumbs_ld, GJ, OG, stats, full, gp)


def short_name(T, code):
    names = [k for k, v in T[0].items() if v == code]
    return min(names, key=len) if names else code


def rally_table(x, det):
    """試合ページの「サーブ権ごとの得点」表。ライブスコアの記録がない試合は何も出さない"""
    ra = det.get('rally')
    if not ra or not ra['home'][0] or not ra['away'][0] or not ra['home'][2] or not ra['away'][2]:
        return ''
    h, a = ra['home'], ra['away']
    rows = [('サイドアウト率(%)', 100.0 * h[3] / h[2], 100.0 * a[3] / a[2], '%d/%d' % (h[3], h[2]), '%d/%d' % (a[3], a[2])),
            ('ブレイク率(%)', 100.0 * h[1] / h[0], 100.0 * a[1] / a[0], '%d/%d' % (h[1], h[0]), '%d/%d' % (a[1], a[0]))]
    out = '<h3>サーブ権ごとの得点</h3><p class="lead">サイドアウト率=相手のサーブで点を取った割合、ブレイク率=自分のサーブで点を取った割合。公式ライブスコアの1点ごとの記録から集計。</p>'
    out += '<div class="scroll"><table class="tbl"><tr><th>項目</th><th class="n">%s</th><th class="n">%s</th></tr>' % (esc(x['home']), esc(x['away']))
    for lab, hv, av, hn, an in rows:
        out += '<tr><td>%s</td><td class="n">%s%.1f</b> <small>%s</small></td><td class="n">%s%.1f</b> <small>%s</small></td></tr>' % (
            lab, '<b>' if hv > av else '<b style="font-weight:400">', hv, hn, '<b>' if av > hv else '<b style="font-weight:400">', av, an)
    return out + '</table></div>'


def team_rally(T):
    """チームページに今季のサイドアウト率・ブレイク率とリーグ内順位（<!--rally-->…<!--/rally-->）を入れる。
    games/data/*.json に保存した1点ごとの集計（rally）を全部足す"""
    short, full, league = T
    tot, first = {}, {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'games', 'data', '*.json'))):
        det = json.loads(rd(os.path.relpath(f, ROOT)))
        ra = det.get('rally')
        if not ra or 'hc' not in det:
            continue
        for side, c in (('home', det['hc']), ('away', det['ac'])):
            t = tot.setdefault(c, [0, 0, 0, 0, 0])
            for i in range(4):
                t[i] += ra[side][i]
            t[4] += 1
        d0 = datetime.date.fromisoformat(det['date'])
        first[det['g']] = min(first.get(det['g'], d0), d0)
    rate = {}
    for c, t in tot.items():
        if t[0] and t[2]:
            rate[c] = (100.0 * t[3] / t[2], 100.0 * t[1] / t[0], t[4])
    n = 0
    for pth in sorted(glob.glob(os.path.join(ROOT, 'teams', '*.html'))):
        code = os.path.splitext(os.path.basename(pth))[0]
        g = league.get(code)
        if not g:
            continue
        rel = 'teams/%s.html' % code
        t = rd(rel)
        t = re.sub(r'\n?<!--rally-->.*?<!--/rally-->', '', t, flags=re.S)
        if code in rate:
            mates = [c for c in rate if league.get(c) == g]
            so_rk = 1 + sum(1 for c in mates if rate[c][0] > rate[code][0])
            br_rk = 1 + sum(1 for c in mates if rate[c][1] > rate[code][1])
            so, br, gp = rate[code]
            body = ('<section><div class="wrap"><h2>サーブ権ごとの得点</h2><p class="lead">%d月%d日以降の%d試合の集計。順位は%sの%dチーム中。'
                    '公式ライブスコアの1点ごとの記録から、このサイトで独自に集計。</p>'
                    '<div class="scroll"><table class="tbl"><tr><th>項目</th><th class="n">数値</th><th class="n">順位</th></tr>'
                    '<tr><td>サイドアウト率(相手のサーブで点を取った割合)</td><td class="n v"><b>%.1f%%</b></td><td class="n">%d位</td></tr>'
                    '<tr><td>ブレイク率(自分のサーブで点を取った割合)</td><td class="n v"><b>%.1f%%</b></td><td class="n">%d位</td></tr></table></div></div></section>') % (
                first[g].month, first[g].day, gp, GJ[g], len(mates), so, so_rk, br, br_rk)
            block = '\n<!--rally-->' + body + '<!--/rally-->'
            k = '\n\n<aside class="ad" aria-label="広告"></aside>'
            if k not in t:
                continue
            t = t.replace(k, block + k, 1)
        if wr(rel, t):
            n += 1
    return n


def game_li(x, T, prefix):
    short, _, _ = T
    hc, ac = short[x['home']], short[x['away']]
    hw = 'w' if int(x['hs']) > int(x['as_']) else ''
    aw = '' if hw else 'w'
    return ('<li class="game"><span class="t %s"><a href="%steams/%s.html">%s</a></span><span class="sc"><a href="%sgames/%s.html">%s<i>-</i>%s</a></span>'
            '<span class="t %s"><a href="%steams/%s.html">%s</a></span><small>%s</small></li>') % (
        hw, prefix, hc, esc(x['home']), prefix, x['id'], x['hs'], x['as_'], aw, prefix, ac, esc(x['away']), esc(x['venue']))


def results_page(g, done, T):
    rel = '%s-results.html' % g
    title = 'SVリーグ%s 試合結果一覧 2026-27 | %s' % (GJ[g], SITE_NAME)
    desc = 'SVリーグ%s 2026-27シーズンの全試合結果(%d試合)。スコアから各試合のセットスコア・チーム記録・個人記録へ。' % (GJ[g], len(done))
    ld = {'@context': 'https://schema.org', '@graph': [crumbs_ld([('ホーム', 'index.html'), (GJ[g], g + '.html'), ('試合結果一覧', rel)])]}
    out = head(title, desc, rel, OG[g], ld, prefix='')
    out += '<section class="band"><div class="wrap"><p class="crumb"><a href="%s.html">%s</a></p><h1>%s 試合結果一覧</h1><p>2026-27シーズン・%d試合。スコアを押すと試合の詳細へ。</p></div></section>\n' % (g, GJ[g], GJ[g], len(done))
    out += '<section><div class="wrap">'
    day = None
    for x in sorted(done, key=lambda x: (-x['y'], -x['m'], -x['d'], x['id'])):
        d, _ = jdate(x)
        if d != day:
            if day:
                out += '</ul>'
            day = d
            out += '<h3 class="day">%d月%d日(%s)</h3><ul class="games">' % (d.month, d.day, WD[d.weekday()])
        out += game_li(x, T, '')
    if day:
        out += '</ul>'
    out += '</div></section>'
    return out + foot(prefix='')


# ---------- link scores on existing pages ----------
LI = re.compile(r'(<li class="game"><span class="t[^"]*"><a href="((?:\.\./)?)teams/(\w+)\.html">[^<]*</a></span><span class="sc">)(?:<a href="[^"]*">)?(\d+<i>-</i>\d+)(?:</a>)?(</span><span class="t[^"]*"><a href="(?:\.\./)?teams/(\w+)\.html">)')


def link_scores(by_key):
    pages = ['men.html', 'women.html', 'index.html'] + ['teams/' + os.path.basename(p) for p in sorted(glob.glob(os.path.join(ROOT, 'teams', '*.html')))]
    n = 0
    for p in pages:
        t = rd(p)
        out = []
        pos = 0
        for day in re.finditer(r'<h3 class="day">(\d+)月(\d+)日\(.\)</h3><ul class="games">(.*?)</ul>', t, re.S):
            mo, dd = int(day.group(1)), int(day.group(2))

            def rep(m):
                gid = by_key.get((mo, dd, m.group(3), m.group(6)))
                if not gid:
                    return m.group(1) + m.group(4) + m.group(5)
                return '%s<a href="%sgames/%s.html">%s</a>%s' % (m.group(1), m.group(2), gid, m.group(4), m.group(5))
            out.append(t[pos:day.start(3)])
            out.append(LI.sub(rep, day.group(3)))
            pos = day.end(3)
        out.append(t[pos:])
        if wr(p, ''.join(out)):
            n += 1
    return n


def team_recent(data, T, ok_ids):
    """チームページに「直近5試合」の欄（<!--recent-->…<!--/recent-->）を入れる"""
    short, full, league = T
    n = 0
    for p in sorted(glob.glob(os.path.join(ROOT, 'teams', '*.html'))):
        code = os.path.splitext(os.path.basename(p))[0]
        g = league.get(code)
        if not g:
            continue
        mine = [x for x in data[g]['games'] if x.get('id') in ok_ids and code in (short.get(x['home']), short.get(x['away']))]
        mine.sort(key=lambda x: (x['y'], x['m'], x['d']))
        last = mine[-5:][::-1]
        rel = 'teams/%s.html' % code
        t = rd(rel)
        t = re.sub(r'\n?<!--recent-->.*?<!--/recent-->', '', t, flags=re.S)
        if last:
            res = []
            for x in last:
                home = short.get(x['home']) == code
                me, op = (int(x['hs']), int(x['as_'])) if home else (int(x['as_']), int(x['hs']))
                res.append('○' if me > op else '●')
            w = res.count('○')
            body = '<section><div class="wrap"><h2>直近5試合</h2><p class="lead">%s(新しい順) ・ %d勝%d敗。スコアを押すと試合の詳細へ。「チームスタッツ」を開くと両チームの比較。</p>' % (''.join(res), w, len(res) - w)
            day = None
            for x in last:
                dd, _ = jdate(x)
                if dd != day:
                    if day:
                        body += '</ul>'
                    day = dd
                    body += '<h3 class="day">%d月%d日(%s)</h3><ul class="games">' % (dd.month, dd.day, WD[dd.weekday()])
                li = game_li(x, T, '../')
                body += li[:-len('</li>')] + game_stats(x['id']) + '</li>'
            body += '</ul><p><a class="more" href="../%s-results.html">%sの全試合結果へ</a></p></div></section>' % (g, GJ[g])
            block = '\n<!--recent-->' + body + '<!--/recent-->'
            k = '\n\n<aside class="ad" aria-label="広告"></aside>'
            if k not in t:
                continue
            t = t.replace(k, block + k, 1)
        if wr(rel, t):
            n += 1
    return n



def rally(gid):
    """公式のライブスコア（1点ごとの記録）から、サーブ側ごとの得点を数える。
    戻り値 {'home': [サーブ数, ブレイク, 受けた数, サイドアウト], 'away': [...]}"""
    src = get('%s/match/detail/%s/?tab=live' % (B, gid))
    r = {'home': [0, 0, 0, 0], 'away': [0, 0, 0, 0]}
    for side, body in re.findall(r'<dd class="(home|away) [a-z]+">(.*?)</dd>', src, re.S):
        li = re.search(r'<li class="(home|away)">.*?<em>(.*?)</em>', body, re.S)
        if not li or li.group(2) not in ('サーブ', 'サーブミス', 'サービスエース'):
            continue  # サーブの記録がない点は数えない
        srv = li.group(1)
        rec = 'away' if srv == 'home' else 'home'
        r[srv][0] += 1
        r[rec][2] += 1
        if side == srv:
            r[srv][1] += 1
        else:
            r[rec][3] += 1
    return r if r['home'][0] + r['away'][0] else None


def serve_eff(ps):
    """サーブ効果率(%)。公式と同じ式：(エース×100＋効果×25−ミス×25)÷打数。打数0や効果の記録が無い保存データは None"""
    srv = sum(p.get('srv', 0) for p in ps)
    if not srv or not all('srv_eff' in p for p in ps):
        return None
    return sum(p.get('ace', 0) * 100 + p['srv_eff'] * 25 - p.get('srv_err', 0) * 25 for p in ps) / srv


def add_srv_eff(gid, det):
    """サーブ効果(srv_eff)が無い古い保存データは、公式の試合詳細から個人記録だけ一度取り直して保存する"""
    if all('srv_eff' in p for t in det.get('players', []) for p in t['list']):
        return det
    try:
        new = parse_detail(get('%s/match/detail/%s/' % (B, gid)))
        if len(new['players']) == 2:
            det['players'] = new['players']
            wr('games/data/%s.json' % gid, json.dumps(det, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
        time.sleep(0.5)
    except Exception as e:
        print('srv_eff skip', gid, e)
    return det


def game_stats(gid):
    """トップページ用のチームスタッツ。サーブ効果とライブスコアが無い保存データは一度だけ取り直して足す"""
    cp = 'games/data/%s.json' % gid
    det = json.loads(rd(cp))
    if 'rally' not in det or any('srv_eff' not in p for t in det['players'] for p in t['list']):
        try:
            new = parse_detail(get('%s/match/detail/%s/' % (B, gid)))
            if len(new['players']) == 2:
                det['players'] = new['players']
            det['rally'] = rally(gid)
            wr(cp, json.dumps(det, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
            time.sleep(0.5)
        except Exception as e:
            print('stats skip', gid, e)
    if len(det.get('players', [])) != 2:
        return ''
    team = {r[0]: (num(r[1]), num(r[2])) for r in det.get('team', [])}
    vals = []
    for i, side in enumerate(('home', 'away')):
        ps = det['players'][i]['list']
        att = sum(p.get('att', 0) for p in ps)
        ok = sum(p.get('att_ok', 0) for p in ps)
        rcv = sum(p.get('rcv', 0) for p in ps)
        rg = sum(p.get('rcv_ex', 0) + p.get('rcv_gd', 0) * 0.5 for p in ps)
        ra = (det.get('rally') or {}).get(side)
        vals.append([
            100.0 * ok / att if att else None,
            team.get('ブロック', (None, None))[i],
            team.get('サーブ', (None, None))[i],
            team.get('相手のミス', (None, None))[i],
            100.0 * rg / rcv if rcv else None,
            serve_eff(ps),
            100.0 * ra[3] / ra[2] if ra and ra[2] else None,
            100.0 * ra[1] / ra[0] if ra and ra[0] else None,
        ])
    labs = [('アタック決定率', 1), ('ブロック', 0), ('サーブ得点', 0), ('相手のミス', 0),
            ('サーブレシーブ成功率', 1), ('サーブ効果率', 1), ('サイドアウト率', 1), ('ブレイク率', 1)]
    rows = ''
    for k, (lab, pct) in enumerate(labs):
        a, b = vals[0][k], vals[1][k]
        if a is None or b is None:
            continue
        f = (lambda v: '%.1f' % v) if pct else (lambda v: '%d' % v)
        rows += '<tr><td%s>%s</td><th>%s%s</th><td%s>%s</td></tr>' % (
            ' class="hi"' if a > b else '', f(a), lab, '(%)' if pct else '', ' class="hi"' if b > a else '', f(b))
    if not rows:
        return ''
    return '<details class="gst"><summary>チームスタッツ</summary><table>%s</table></details>' % rows


def index_latest(data, T, ok_ids):
    """トップページに「今日の結果」の欄（<!--latest-->…<!--/latest-->）を入れる。
    今日（日本時間）に試合があれば今日、なければ結果が出ている最新の日を男女別に載せる。"""
    short, _, _ = T
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()

    def gday(x):
        return datetime.date(x['y'], x['m'], x['d'])

    cols, days = [], set()
    for g in ('men', 'women'):
        gs = [x for x in data[g]['games'] if x['home'] in short and x['away'] in short]
        if any(gday(x) == today for x in gs):
            day = today
        else:
            done = [gday(x) for x in gs if x.get('id') in ok_ids and gday(x) <= today]
            day = max(done) if done else None
        body = '<div><h3 class="lg">%sの結果</h3>' % GJ[g]
        if day is None:
            body += '<p class="mute">まだ結果はありません。</p></div>'
            cols.append(body)
            continue
        days.add(day)
        xs = [x for x in gs if gday(x) == day]
        fin = [x for x in xs if x.get('id') in ok_ids]
        live = [x for x in xs if x not in fin and x.get('live')]
        rest = [x for x in xs if x not in fin and not x.get('live')]
        note = ['%d試合終了' % len(fin)]
        if live:
            note.append('%d試合 試合中' % len(live))
        if rest:
            note.append('%d試合 これから' % len(rest))
        body += '<h3 class="day">%d月%d日(%s)</h3> <small class="mute">%s</small><ul class="games">' % (day.month, day.day, WD[day.weekday()], ' ・ '.join(note))
        for x in fin:
            li = game_li(x, T, '')
            body += li[:-len('</li>')] + game_stats(x['id']) + '</li>'
        for x in live + rest:
            pill = '試合中 %s' % x['live'] if x.get('live') else (x.get('time') or '-')
            body += ('<li class="game"><span class="t"><a href="teams/%s.html">%s</a></span><span class="sc tm">%s</span>'
                     '<span class="t"><a href="teams/%s.html">%s</a></span><small>%s</small></li>') % (
                short[x['home']], esc(x['home']), pill, short[x['away']], esc(x['away']), esc(x['venue']))
        body += '</ul><p><a class="more" href="%s-results.html">%sの全試合結果へ</a> <a class="more" href="best7.html#%s">今週のベスト6</a></p></div>' % (g, GJ[g], g)
        cols.append(body)
    head = '今日の結果' if days == {today} else '最新の結果'
    block = ('\n<!--latest--><section><div class="wrap">\n<h2>%s</h2><p class="lead">勝ったチームに「勝」の印。スコアを押すとセットごとの得点や選手の記録へ。「チームスタッツ」を開くと両チームの比較。</p>\n'
             '<div class="cols">%s</div>\n</div></section><!--/latest-->') % (head, ''.join(cols))
    t = rd('index.html')
    t = re.sub(r'\n?<!--latest-->.*?<!--/latest-->\n?', '', t, flags=re.S)
    k = '</div></section>\n\n<section><div class="wrap">\n<h2>次の試合</h2>'
    if k not in t:
        print('latest: anchor not found')
        return False
    t = t.replace(k, '</div></section>\n' + block + '\n\n<section><div class="wrap">\n<h2>次の試合</h2>', 1)
    return wr('index.html', t)


def sitemap(rels):
    p = 'sitemap.xml'
    t = rd(p)
    today = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)).date().isoformat()
    add = ''
    for rel in rels:
        if '<loc>%s%s</loc>' % (SITE, rel) not in t:
            add += '  <url><loc>%s%s</loc><lastmod>%s</lastmod></url>\n' % (SITE, rel, today)
    if add:
        t = t.replace('</urlset>', add + '</urlset>')
        wr(p, t)


def standings_json(data, T):
    """順位シミュレーター(sim.html)用の現在の順位表 sim/standings.json"""
    short, full, _ = T
    out = {}
    for g in ('men', 'women'):
        out[g] = [{'code': short.get(s['team'], ''), 'name': s['team'], 'full': full.get(short.get(s['team'], ''), s['team']),
                   'conf': s.get('conf', ''), 'gp': s['gp'], 'w': s['w'], 'l': s['l'], 'pt': s['pt'], 'sw': s['sw'], 'sl': s['sl']}
                  for s in data[g]['standings']]
    # 順位表に入っている(終わった)試合。predict/games.json が古くても二重に数えないように
    out['done'] = sorted(x['id'] for g in ('men', 'women') for x in data[g]['games'] if x.get('hs') and x.get('as_') and x.get('id'))
    wr('sim/standings.json', json.dumps(out, ensure_ascii=False, separators=(',', ':')) + '\n')


RECHECK_DAYS = 14


def recheck(done, today):
    """保存済みの試合を公式の試合詳細と照合し、訂正があれば games/data/<id>.json を書き換える。
    公式記録の訂正はほとんどが試合後数日以内なので、14日以内の試合は毎回、それより前は14日に1回ずつ見る。
    取得できない・記録が欠けているときは保存済みのデータを残す。"""
    def due(x):
        if not os.path.exists(os.path.join(ROOT, 'games/data/%s.json' % x['id'])):
            return False
        return (today - jdate(x)[0]).days <= RECHECK_DAYS or (int(x['id']) + today.toordinal()) % RECHECK_DAYS == 0

    def load(x):
        try:
            return x, parse_detail(get('%s/match/detail/%s/' % (B, x['id']))), None
        except Exception as e:
            return x, None, e

    todo = [x for x in done if due(x)]
    fixed, failed = [], 0
    with ThreadPoolExecutor(4) as ex:
        for x, new, err in ex.map(load, todo):
            if err or not new['sets'] or len(new['players']) != 2 or not all(s['list'] for s in new['players']):
                print('recheck skip', x['id'], err or 'no record')
                failed += 1
                continue
            cp = 'games/data/%s.json' % x['id']
            det = json.loads(rd(cp))
            diff = [k for k in ('time', 'sets', 'team', 'players', 'highlight') if new[k] and new[k] != det.get(k)]
            if not diff:
                continue
            if 'sets' in diff:  # スコア入りの共有画像も作り直す
                img = os.path.join(ROOT, 'ogp', 'games', '%s.png' % x['id'])
                if os.path.exists(img):
                    os.remove(img)
            det.update({k: new[k] for k in diff})
            if 'rally' in det and set(diff) & {'sets', 'team', 'players'}:  # サーブ側ごとの集計も訂正後の記録から取り直す
                try:
                    det['rally'] = rally(x['id']) or det['rally']
                except Exception as e:
                    print('rally skip', x['id'], e)
            wr(cp, json.dumps(det, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
            if diff != ['highlight']:
                fixed.append('%s(%s)' % (x['id'], ','.join(diff)))
    print('recheck: %d games, corrected %d, skipped %d %s' % (len(todo), len(fixed), failed, ' '.join(fixed)))


def main():
    data = json.load(open(sys.argv[1], encoding='utf-8'))
    T = team_maps()
    P = player_index()
    short = T[0]
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()
    by_key, rels, fetched, failed = {}, [], 0, 0
    try:  # 今季の全日程（data.json に無い10月などの試合も試合ページを作る。tools/h2h.py が games/season.json に保存）
        season = H2.season_games(data, today)
    except Exception as e:
        print('season skip', e)
        season = None
    done_by = {}
    for g in ('men', 'women'):
        games = list(data[g]['games'])
        if season:
            have = set(x.get('id') for x in games)
            games += [x for x in season[g] if x.get('id') and x['id'] not in have]
        done_by[g] = [x for x in games if x.get('hs') and x.get('as_') and x.get('id')
                      and x['home'] in short and x['away'] in short]
    recheck(done_by['men'] + done_by['women'], today)
    for g in ('men', 'women'):
        ok = []
        for x in done_by[g]:
            cp = 'games/data/%s.json' % x['id']
            if os.path.exists(os.path.join(ROOT, cp)):
                det = json.loads(rd(cp))
            else:
                try:
                    det = parse_detail(get('%s/match/detail/%s/' % (B, x['id'])))
                except Exception as e:
                    print('skip', x['id'], e)
                    failed += 1
                    continue
                if not det['sets'] or len(det['players']) < 2:
                    print('skip (no record yet)', x['id'])
                    failed += 1
                    continue
                wr(cp, json.dumps(det, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
                fetched += 1
                time.sleep(0.5)
            if 'rally' not in det or 'date' not in det:  # サイドアウト率・ブレイク率用。一度だけ取る（取れなければ None を保存して取り直さない）
                try:
                    if 'rally' not in det:
                        det['rally'] = rally(x['id'])
                        time.sleep(0.5)
                    # チームページの通算に使う。data.json の期間から外れた試合も数えられるように保存しておく
                    det['g'], det['hc'], det['ac'] = g, short[x['home']], short[x['away']]
                    det['date'] = jdate(x)[0].isoformat()
                    wr(cp, json.dumps(det, ensure_ascii=False, indent=0, sort_keys=True) + '\n')
                except Exception as e:
                    print('rally skip', x['id'], e)
            det = add_srv_eff(x['id'], det)  # 個人記録のサーブ効果率用
            wr('games/%s.html' % x['id'], game_page(g, x, det, T, P))
            by_key[(x['m'], x['d'], short[x['home']], short[x['away']])] = x['id']
            rels.append('games/%s.html' % x['id'])
            ok.append(x)
        wr('%s-results.html' % g, results_page(g, ok, T))
        rels.insert(0, '%s-results.html' % g)
    for g in ('men', 'women'):  # 男子・女子ページの「最新の結果」の下に一覧へのリンク（一度だけ入れる）
        t = rd(g + '.html')
        k = '<p><a class="more" href="%s-stats.html">' % g
        if 'href="%s-results.html"' % g not in t and k in t:
            wr(g + '.html', t.replace(k, '<p><a class="more" href="%s-results.html">%sの全試合結果へ</a> <a class="more" href="%s-stats.html">' % (g, GJ[g], g), 1))
    standings_json(data, T)
    team_recent(data, T, set(by_key.values()))
    team_rally(T)
    try:  # チームページの「今季の対戦成績」（今季の全日程を games/season.json に保存。失敗しても他の更新は止めない）
        print('h2h: %d team pages' % H2.build(rd, wr, esc, T, data, WD, game_li, season=season))
    except Exception as e:
        print('h2h skip', e)
    rels.insert(0, best7_page(T, P))
    rels += previews(data, T, P)
    rels += extras_run(T, P)
    index_latest(data, T, set(by_key.values()))
    try:  # 観戦ガイド・チケット発売日（チケットVから取得。失敗しても他の更新は止めない）
        import tickets as TK
        rels.insert(0, TK.build())
    except Exception as e:
        print('tickets skip', e)
    try:  # 選手クイズの問題 quiz.json（players.html から作る。失敗しても他の更新は止めない）
        import quiz_build as QZ
        print('quiz: %d questions' % len(QZ.build()))
    except Exception as e:
        print('quiz skip', e)
    linked = link_scores(by_key)
    sitemap(rels)
    AV.build()
    print('match: %d games, fetched %d, skipped %d, pages linked %d' % (len(by_key), fetched, failed, linked))


if __name__ == '__main__':
    main()
