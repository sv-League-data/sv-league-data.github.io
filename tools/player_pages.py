#!/usr/bin/env python3
"""個人ページがない選手のページ（players/<選手ID>.html）を作り、全ページのリンクをつなぐ。

選手名鑑（players.html）のカードがチームページ（teams/<チーム>.html#<選手ID>）を指している選手が対象。
プロフィールは tools/player_profiles.json（リーグ公式・クラブ公式の発表だけ。推測で足さない）。
JSON に無い選手は作らず、名前を表示する。新加入選手は、名鑑・チームページに足したあと JSON に書いてこれを実行する。

JSON の項目:
  name 名前（取り違え防止。名鑑と違うと止まる） / birth 生年月日 / from 出身 / height 身長 / reach 最高到達点
  career [[時期, 学校・チーム, 補足(省略可)], ...] / source [[表示名, URL], ...]
  official 公式記録での名前が名鑑と違うとき（player_ranks.py・match_build.py が照合に使う）
  pos・nat・intern  名鑑のポジション・国籍・内定の札を直すとき

使い方: リポジトリのルートで `python3 tools/player_pages.py`（何度実行しても同じ結果）
続けて player_ranks.py → match_build.py（update.py から）→ player_sns.py → player_roma.py → seo_build.py を実行する。
"""
import datetime
import glob
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://svdataleague.com/'
POS = {'OH': 'アウトサイドヒッター', 'OP': 'オポジット', 'MB': 'ミドルブロッカー', 'S': 'セッター', 'L': 'リベロ'}
CARD = r'<article class="pc".*?</article>'
AD = '<aside class="ad" aria-label="広告"></aside>'


def rd(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f:
        return f.read()


def wr(p, t):
    with open(os.path.join(ROOT, p), 'w', encoding='utf-8') as f:
        f.write(t)


def one(pat, rep, t):
    """必ず1か所だけ置き換える（ページの形が変わったら黙って進まず止まる）"""
    t, n = re.subn(pat, lambda m: rep, t, count=1, flags=re.S)
    if n != 1:
        raise SystemExit('pattern not found: ' + pat)
    return t


def parse_card(a):
    code, pid = re.search(r'href="teams/(\w+)\.html#(\w+)"', a).groups()
    h3 = re.search(r'<h3>(.*?)</h3>', a).group(1)
    c = dict(pid=pid, code=code, intern='class=tag' in h3, name=re.sub(r'\s*<span.*?</span>', '', h3),
             team=re.search(r'<div class="team">(.*?)</div>', a).group(1), g=re.search(r'data-g="(\w+)"', a).group(1),
             no='', pos='', height='', reach='', nat='', stats='<ul>' in a)
    for x in re.search(r'<p class="meta">(.*?)</p>', a).group(1).split('・'):
        if re.fullmatch(r'#\d+', x):
            c['no'] = x
        elif x in POS.values():
            c['pos'] = x
        elif re.fullmatch(r'\d+cm', x):
            c['height'] = x
        elif x.startswith('到達'):
            c['reach'] = x[2:]
        elif x:
            c['nat'] = x
    return c


def merge(c, e):
    if e['name'] != c['name']:
        raise SystemExit('%s: 名鑑は %s、JSONは %s' % (c['pid'], c['name'], e['name']))
    if e.get('height'):
        c['height'] = '%dcm' % e['height']
    if e.get('reach'):
        c['reach'] = '%dcm' % e['reach']
    if e.get('pos'):
        c['pos'] = POS[e['pos']]
    c['nat'] = e.get('nat', c['nat'])
    c['intern'] = c['intern'] or bool(e.get('intern'))
    c['pcode'] = next(k for k, v in POS.items() if v == c['pos'])
    c['school'] = next((x[1] for x in e['career'] if x[0] == '高校'), '')
    return c


def meta_line(c):
    return '・'.join(x for x in (c['no'], c['pos'], c['height'], c['reach'] and '到達' + c['reach'], c['nat']) if x)


def card(a, c, e):
    """名鑑のカード: リンク先・メタ・出身校・検索語"""
    a = a.replace('teams/%s.html#%s"' % (c['code'], c['pid']), 'players/%s.html"' % c['pid'])
    a = one(r'<h3>.*?</h3>', '<h3>%s%s</h3>' % (c['name'], ' <span class=tag>内定</span>' if c['intern'] else ''), a)
    sch = re.fullmatch(r'(.*?)(?:\(([^()]*)\))?', c['school'])
    line = '<p class="sch"><span>出身校</span>%s</p>' % c['school'] if c['school'] else ''
    a = one(r'<p class="meta">.*?</p>', '<p class="meta">%s</p>%s' % (meta_line(c), line), a)
    for k, v in (('h', sch.group(2) or ''), ('p', c['pcode']), ('c', '1'), ('i', '1' if c['intern'] else '0')):
        a = one(r' data-%s="[^"]*"' % k, ' data-%s="%s"' % (k, v), a)
    q, sep, roma = re.search(r' data-q="([^"]*)"', a).group(1).partition(' |')
    k = min(q.index(v) for v in POS.values() if v in q)  # 名前＋チーム＋ポジション＋国籍 の並び
    q = q[:k] + c['pos'] + (c['nat'] or '日本')
    q += ' '.join(x[1] for x in e['career']).lower() + (sch.group(2) or '')
    return one(r' data-q="[^"]*"', ' data-q="%s"' % (html.escape(q, quote=True) + sep + roma), a)


def mate(c):
    return ' '.join(x for x in (c['no'], c['pcode'], c['height'], c['nat']) if x)


def sources(e):
    return ' '.join('<a href="%s" rel="noopener">%s</a>' % (html.escape(u, quote=True), n) for n, u in e['source'])


def mates(pid, pages):
    """同じチームの2ページのチームメイト欄から、本人を除いた全員分の欄を組み立てる"""
    def items(t):
        return re.findall(r'<li><span><a href="[^"]*?(\w+)(?:\.html)?">.*?</li>', t), re.findall(r'<li>.*?</li>', t)
    lists = {}
    for p, t in pages.items():
        ids, lis = items(re.search(r'<ul class="kv mates">(.*?)</ul>', t, re.S).group(1))
        lists[p] = list(zip(ids, lis))
    a, b = list(lists)[:2]
    out, me = list(lists[a]), next(x for x in lists[b] if x[0] == a)
    order = [x[0] for x in lists[b]]
    nxt = next((x for x in order[order.index(a) + 1:] if x in dict(out)), None)
    if nxt is None:
        out.append(me)
    else:
        out.insert([x[0] for x in out].index(nxt), me)
    return ''.join(li for i, li in out if i != pid)


def page(c, e, pages, short):
    t = next(iter(pages.values()))
    pid, rel = c['pid'], 'players/%s.html' % c['pid']
    title = '%s(%s) 経歴・%s | SVリーグ ファンデータ' % (c['name'], short, '成績・スタッツ' if c['stats'] else 'プロフィール')
    desc = '%s(%s)のプロフィール。%s。%s高校からの経歴も掲載。' % (
        c['name'], c['team'], '・'.join(x for x in (c['no'], c['pos'], c['height'], c['nat']) if x),
        c['school'] + '出身。' if c['school'] else '')
    if not any(x[0] in ('高校', '大学') for x in e['career']):
        desc = desc.replace('高校からの経歴', '経歴')
    t = one(r'<title>.*?</title>', '<title>%s</title>' % title, t)
    t = one(r'<link rel="canonical" href="[^"]*">', '<link rel="canonical" href="%s%s">' % (SITE, rel), t)
    for k, v in (('name="description"', desc), ('property="og:title"', title), ('property="og:description"', desc),
                 ('property="og:url"', SITE + rel)):
        t = one(r'<meta %s content="[^"]*">' % k, '<meta %s content="%s">' % (k, html.escape(v, quote=True)), t)
    # 本文: 見出し・経歴は作り直し、チームメイト・次の試合・フッターは同じチームのページのものを使う。スタッツ・試合ごとの成績は日々の更新が入れる
    g = '男子' if c['g'] == 'men' else '女子'
    line = [c['team'], 'SVリーグ' + g, e['birth'] + '生まれ'] + ([e['from'] + '出身'] if e.get('from') else [])
    boxes = [('背番号', c['no']), ('ポジション', c['pos']), ('身長', c['height']), ('最高到達点', c['reach']), ('国籍', c['nat'])]
    hero = '<section class="band"><div class="wrap"><p class="crumb"><a href="../players.html">選手名鑑</a> / <a href="../teams/%s.html">%s</a></p>\n' % (c['code'], c['team'])
    hero += '<h1>%s%s</h1><p>%s</p>\n' % (c['name'], ' <span class="tag big">内定</span>' if c['intern'] else '', ' ・ '.join(line))
    hero += '<div class="stat-row">%s</div></div></section>\n' % ''.join('<div><small>%s</small><b>%s</b></div>' % x for x in boxes if x[1])
    tl = ''.join('<li><span class="when">%s</span><div><b>%s</b>%s</div></li>' % (x[0], x[1], '<p>%s</p>' % x[2] if len(x) > 2 else '') for x in e['career'])
    lead = '高校からの歩み。' if c['school'] else 'これまでの歩み。'
    car = '<section><div class="wrap"><h2>経歴</h2><p class="lead">%s</p><ol class="tl">%s</ol><p class="note">出典: %s</p></div></section>\n' % (lead, tl, sources(e))
    i = t.index('<section class="band">')
    j = t.index('<section><div class="wrap cols">')
    t = t[:i] + hero + car + t[j:]
    t = re.sub(r'\n?<!--games-->.*?<!--/games-->', '', t, flags=re.S)
    old = re.search(r'<ul class="kv mates">(.*?)</ul>', t, re.S)
    return t[:old.start(1)] + '\n' + mates(pid, pages) + t[old.end(1):]


def main():
    prof = json.load(open(os.path.join(ROOT, 'tools', 'player_profiles.json'), encoding='utf-8'))
    book = rd('players.html')
    todo, missing = {}, []
    for a in re.findall(CARD, book, re.S):
        if 'href="players/' in a:
            continue
        c = parse_card(a)
        if c['pid'] not in prof:
            missing.append(c['name'])
            continue
        if os.path.exists(os.path.join(ROOT, 'players', c['pid'] + '.html')):
            raise SystemExit('ページが既にある: ' + c['pid'])
        todo[c['pid']] = merge(c, prof[c['pid']])

    made = {}
    for pid, c in todo.items():
        pages = {}
        for f in sorted(glob.glob(os.path.join(ROOT, 'players', '*.html'))):
            t = rd(os.path.relpath(f, ROOT))
            if '/ <a href="../teams/%s.html">' % c['code'] in t:
                pages[os.path.basename(f)[:-5]] = t
        short = re.search(r'<title>[^<]*?\(([^()]*)\) ', next(iter(pages.values()))).group(1)
        made[pid] = page(c, prof[pid], pages, short)
    for pid, t in made.items():
        wr('players/%s.html' % pid, t)

    def fix_card(m):
        x = re.search(r'href="teams/\w+\.html#(\w+)"', m.group(0))
        c = todo.get(x.group(1)) if x else None
        return card(m.group(0), c, prof[c['pid']]) if c else m.group(0)
    if todo:
        book = re.sub(CARD, fix_card, book, flags=re.S)
        n = len(re.findall(r'<span class=tag>内定</span>', book))
        book = re.sub(r'内定選手\d+人', '内定選手%d人' % n, book)
        wr('players.html', book)

    # チームページの選手表・全選手ページのチームメイト欄
    for f in glob.glob(os.path.join(ROOT, 'teams', '*.html')) + glob.glob(os.path.join(ROOT, 'players', '*.html')):
        p = os.path.relpath(f, ROOT)
        t = s = rd(p)
        for pid, c in todo.items():
            if '#%s"' % pid not in s:
                continue
            old = '../teams/%s.html#%s"' % (c['code'], pid)
            new = '../players/%s.html"' % pid
            s = re.sub(r'(<li><span><a href=")%s(>[^<]*</a></span><b>)[^<]*(</b></li>)' % re.escape(old),
                       lambda m: m.group(1) + new + m.group(2) + mate(c) + m.group(3), s)
            if p.startswith('teams'):
                tag = ' <span class=tag>内定</span>' if c['intern'] else ''
                s = re.sub(r'(<tr id="%s"><td class="n">[^<]*</td><td class="tm"><a href=")%s(>[^<]*</a>)[^/]*?(?:</span>)?</td><td>[^<]*</td><td class="n">\d*</td><td class="hide">[^<]*</td>' % (pid, re.escape(old)),
                           lambda m: '%s%s%s%s</td><td>%s</td><td class="n">%s</td><td class="hide">%s</td>' % (
                               m.group(1), new, m.group(2), tag, c['pos'], c['height'][:-2], c['nat'] or '日本'), s)
            s = s.replace(old, new)
        if s != t:
            wr(p, s)

    sm = t = rd('sitemap.xml')
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).date().isoformat()
    for pid in todo:
        loc = '<loc>%splayers/%s.html</loc>' % (SITE, pid)
        if loc not in sm:
            sm = sm.replace('</urlset>', '  <url>%s<lastmod>%s</lastmod></url>\n</urlset>' % (loc, today))
    if sm != t:
        wr('sitemap.xml', sm)
    import player_meta  # 検索結果向けのタイトルと説明を全選手ページでそろえる
    player_meta.main()
    print('player_pages: made %d' % len(made) + (' / プロフィールが無く作れない: ' + '、'.join(missing) if missing else ''))


if __name__ == '__main__':
    main()
