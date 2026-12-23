#!/usr/bin/env python3
"""公式サイトの個人ランキング全項目を取得し、選手ページ(players/*.html)の「スタッツ」欄を書き換える。
使い方: リポジトリのルートで python3 tools/player_ranks.py
"""
import html, json, os, re, sys, unicodedata, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stat_counts as SC

E = html.escape
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEASON = {'men': ('759', '411'), 'women': ('758', '410')}
# (公式カテゴリID, 表示名, 単位, トップ10を強調するか)
GROUPS = [
    ('得点', [('11', '総得点', '', True)]),
    ('アタック', [('1', 'アタック決定率', '%', True), ('13', 'フロントアタック決定率', '%', True),
                 ('2', 'バックアタック決定率', '%', True), ('3', 'アタック決定本数', '', True),
                 ('14', 'フロントアタック決定本数', '', True), ('15', 'バックアタック決定本数', '', True),
                 ('4', 'アタック決定本数(1セットあたり)', '', True)]),
    ('ブロック', [('5', 'ブロック決定本数', '', True), ('6', 'ブロック決定本数(1セットあたり)', '', True)]),
    ('サーブ', [('9', 'サーブ得点', '', True), ('16', 'サーブ効果', '', True),
               ('7', 'サーブ効果率', '%', True), ('10', 'サーブ失点', '', False)]),
    ('レシーブ', [('8', 'サーブレシーブ成功率', '%', True)]),
    ('出場', [('17', '出場試合数', '', False), ('18', '出場セット数', '', False),
             ('12', 'グリーンカード枚数', '', False)]),
]

def norm(x):
    x = unicodedata.normalize('NFKC', x)
    return re.sub(r'[\s・･\.\-=＝]', '', x).lower()

ALIAS = {norm('アマンダ・ダニエラ・コネオ・カルドナ'): norm('アマンダ・ダニエラ・カルドナ・コネオ'),
         norm('トラン・ティ・ビック・トゥイ'): norm('トラン トゥイ・ティ・ビック')}

def fetch(g, cid):
    s, r = SEASON[g]
    url = (f'https://www.svleague.jp/record/sv/{g}/?type=player_ranking'
           f'&season={s}&round={r}&category={cid}&leg=0')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (fan-data-bot)'})
    t = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'replace')
    tb = re.search(r'<table class="striped">(.*?)</table>', t, re.S)
    if not tb:
        raise RuntimeError(f'table not found: {g} {cid}')
    rows = []
    for tr in re.split(r'<tr>', tb.group(1).split('<tbody>')[-1])[1:]:
        cells = [html.unescape(re.sub(r'<[^>]+>', '', c)).strip()
                 for c in re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)]
        if len(cells) >= 4 and cells[0].isdigit():
            rows.append(cells)
    return rows

def num(v):
    try:
        return float(re.sub(r'[^\d.\-]', '', v))
    except ValueError:
        return 0.0

def main():
    P = open(os.path.join(ROOT, 'players.html'), encoding='utf-8').read()
    idx = {}
    for m in re.finditer(r'<article class="pc"([^>]*)>(.*?)</article>', P, re.S):
        a = dict(re.findall(r'data-(\w)="([^"]*)"', m.group(1)))
        name = html.unescape(re.search(r'<h3>(.*?)</h3>', m.group(2)).group(1))
        href = re.search(r'href="(players/[^"]+)"', m.group(2))
        if href:
            idx[(a['g'], norm(name))] = href.group(1)
    # 公式記録での名前が名鑑と違う選手（tools/player_profiles.json の official）
    prof = json.load(open(os.path.join(ROOT, 'tools', 'player_profiles.json'), encoding='utf-8'))
    for pid, e in prof.items():
        if e.get('official'):
            idx.setdefault(('men' if pid[0] == 'm' else 'women', norm(e['official'])), 'players/%s.html' % pid)
    ranks = {}  # href -> {cid: (pos, val, total, top, 成功/本数)}
    for g in ('men', 'women'):
        for _, items in GROUPS:
            for cid, title, unit, _ in items:
                rows = fetch(g, cid)
                if not rows:
                    continue
                top = num(rows[0][3])
                for r in rows:
                    k = ALIAS.get(norm(r[1]), norm(r[1]))
                    href = idx.get((g, k))
                    if href:
                        ranks.setdefault(href, {})[cid] = (int(r[0]), r[3] + unit, len(rows), top, SC.small(cid, r))
    n = 0
    for fn in sorted(os.listdir(os.path.join(ROOT, 'players'))):
        href = 'players/' + fn
        path = os.path.join(ROOT, href)
        s = open(path, encoding='utf-8').read()
        g = 'men' if fn.startswith('m') else 'women'  # 生年月日の無いページは見出しの並びが違うので、IDの頭文字で見る
        gj = '男子' if g == 'men' else '女子'
        rk = ranks.get(href, {})
        body = []
        for gname, items in GROUPS:
            bars = []
            for cid, title, unit, hl in items:
                if cid not in rk:
                    continue
                pos, val, tot, top, cnt = rk[cid]
                w = num(val) / top * 100 if top else 0
                cls = ' first' if hl and pos <= 10 else ''
                bars.append(f'<div class="bar{cls}"><span class="pos">{pos}</span><div class="who"><b>{E(title)}</b>'
                            f'<small>{gj}{pos}位 / {tot}人中(1位比 {w:.0f}%)</small><div class="trk"><i style="width:{min(w,100):.1f}%"></i></div></div>'
                            f'<span class="val">{E(val)}{cnt}</span></div>')
            if bars:
                body.append(f'<h3 class="bgrp">{gname}</h3><div class="bars">{"".join(bars)}</div>')
        if body:
            inner = ''.join(body)
        else:
            inner = '<p class="note">今シーズンの公式ランキングにはまだ入っていません。</p>'
        sec = ('<section><div class="wrap"><h2>スタッツ</h2><p class="lead">公式記録の個人ランキング全項目での現在の順位。'
               '棒は各項目の1位を100%とした比較で、金色はトップ10。率の項目は規定の本数に達した選手だけが対象。'
               f'{SC.FORMULA[SC.SERVE]}{SC.FORMULA[SC.RECEIVE]}</p>'
               f'{inner}</div></section>')
        if '<h2>スタッツ</h2>' in s:
            s2, c = re.subn(r'<section><div class="wrap"><h2>スタッツ</h2>.*?</div></section>(?=\s*<section|\s*<aside|\s*</main>|\s*<footer)',
                            lambda m: sec, s, count=1, flags=re.S)
        else:
            s2, c = re.subn(r'(<section class="band">.*?</section>)', lambda m: m.group(1) + '\n' + sec, s, count=1, flags=re.S)
        if c != 1:
            print('skip', fn, file=sys.stderr)
            continue
        if s2 != s:
            open(path, 'w', encoding='utf-8').write(s2)
            n += 1
    print(f'updated {n} player pages; ranked players {len(ranks)}')

if __name__ == '__main__':
    main()
