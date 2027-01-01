#!/usr/bin/env python3
"""選手ページ（players/*.html）の検索結果向けタイトルと説明（title・description・og:title・og:description）を、
ページのヒーロー欄（チーム・背番号・ポジション・身長・最高到達点）から作り直す。

検索では「選手名 身長」「選手名 体重」「選手名 成績」のように探されるので、タイトルに身長とポジション、
説明に背番号・最高到達点とページに載っている内容（今季の成績・個人ランキングの順位・試合ごとの成績・経歴）を入れる。
日々変わる数字（得点・順位）は入れない（毎日の更新でタイトルが変わらないように）。体重は公式の発表がないので載せない。

使い方: リポジトリのルートで `python3 tools/player_meta.py`（何度実行しても同じ結果）。
player_pages.py の最後からも呼ばれる。続けて seo_build.py を実行すると JSON-LD も新しい説明になる。
"""
import glob
import html
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUFFIX = ' | SVリーグ ファンデータ'


def text_of(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def build(src):
    """(title, description) を返す。ヒーロー欄が読めないページは None"""
    t = re.search(r'<title>([^<]*?)\(([^()]*)\) ', src)
    h1 = re.search(r'<h1>(.*?)</h1>\s*(?:<p class="roma"[^>]*>.*?</p><!--/roma-->)?\s*<p>(.*?)</p>', src, re.S)
    row = re.search(r'<div class="stat-row">(.*?)</div></div>', src, re.S)
    if not (t and h1 and row):
        return None
    name, short = t.group(1).strip(), t.group(2).strip()
    line = [p.strip() for p in text_of(h1.group(2)).split('・')]
    team = line[0]
    league = next((p for p in line if p.startswith('SVリーグ')), '')
    box = dict((text_of(k), text_of(v)) for k, v in re.findall(r'<div><small>(.*?)</small><b>(.*?)</b></div>', row.group(1) + '</div>'))
    no, pos, height, reach = box.get('背番号', ''), box.get('ポジション', ''), box.get('身長', ''), box.get('最高到達点', '')
    has_stats = '<h2>スタッツ</h2>' in src
    has_games = '<!--games-->' in src
    has_career = '<h2>経歴</h2>' in src

    head = '・'.join(x for x in ('身長' + height if height else '', pos) if x)
    title = '%s(%s) %s%s' % (name, short, head + '・' if head else '', '成績' if has_stats else 'プロフィール')

    spec = '・'.join(x for x in (no, pos, '身長' + height if height else '', '最高到達点' + reach if reach else '') if x)
    have = []
    if has_stats:
        have.append('今季の成績と個人ランキングの順位')
    if has_games:
        have.append('試合ごとの成績')
    if has_career:
        have.append('高校からの経歴' if '<span class="when">高校</span>' in src else '経歴')
    desc = '%s%sの%s選手%s。' % (team, '(%s)' % league if league else '', name, '（%s）' % spec if spec else '')
    if have:
        desc += '、'.join(have) + 'を掲載。'
    return title + SUFFIX, desc


def put(src, title, desc):
    src = re.sub(r'<title>.*?</title>', lambda m: '<title>%s</title>' % html.escape(title, quote=False), src, count=1)
    for k, v in (('name="description"', desc), ('property="og:title"', title), ('property="og:description"', desc),
                 ('name="twitter:title"', title), ('name="twitter:description"', desc)):
        src = re.sub(r'<meta %s content="[^"]*">' % re.escape(k),
                     lambda m, k=k, v=v: '<meta %s content="%s">' % (k, html.escape(v, quote=True)), src, count=1)
    return src


def main():
    changed = skipped = 0
    for path in sorted(glob.glob(os.path.join(ROOT, 'players', '*.html'))):
        with open(path, encoding='utf-8') as f:
            src = f.read()
        r = build(src)
        if not r:
            skipped += 1
            continue
        out = put(src, *r)
        if out != src:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(out)
            changed += 1
    print('player_meta: %d pages changed, %d skipped' % (changed, skipped))


if __name__ == '__main__':
    main()
