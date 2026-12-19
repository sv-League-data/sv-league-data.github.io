#!/usr/bin/env python3
"""選手ページのヒーロー欄（名前の下）にローマ字表記を入れ、選手名鑑のカードの検索語（data-q）にも足す。

データは tools/player_roma.json（選手ID → 表記。Wikidata の英語ラベル。作り方は player_roma_lookup.py）。
何度実行しても同じ結果になる（前回入れた分を消してから入れ直す）。毎日の更新はこの欄に触らない。
"""
import html
import json
import os
import re
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    data = json.load(open(os.path.join(ROOT, 'tools', 'player_roma.json'), encoding='utf-8'))
    n_page = 0
    for f in sorted(os.listdir(os.path.join(ROOT, 'players'))):
        if not f.endswith('.html'):
            continue
        p = os.path.join(ROOT, 'players', f)
        t = open(p, encoding='utf-8').read()
        s = re.sub(r'<p class="roma"[^>]*>.*?</p><!--/roma-->', '', t)
        e = data.get(f[:-5])
        if e:
            i = s.find('</h1>', s.find('<section class="band">'))
            if i < 0:
                raise SystemExit('h1 not found: ' + f)
            i += len('</h1>')
            s = s[:i] + '<p class="roma" lang="en">%s</p><!--/roma-->' % html.escape(e['en']) + s[i:]
            n_page += 1
        if s != t:
            open(p, 'w', encoding='utf-8').write(s)

    p = os.path.join(ROOT, 'players.html')
    t = open(p, encoding='utf-8').read()
    n_card = 0

    def card(m):
        nonlocal n_card
        a = re.sub(r' data-q="([^"]*?)(?: \|[^"]*)?"', r' data-q="\1"', m.group(0), count=1)
        mm = re.search(r'href="(?:players/|teams/\w+\.html#)(\w+?)(?:\.html)?"', a)
        e = data.get(mm.group(1)) if mm else None
        if not e:
            return a
        n_card += 1
        q = e['en'].lower()
        plain = ''.join(c for c in unicodedata.normalize('NFKD', q) if not unicodedata.combining(c))
        if plain != q:  # Shūzō → shuzo でも探せるように
            q += ' ' + plain
        return re.sub(r' data-q="([^"]*)"', lambda x: ' data-q="%s |%s"' % (x.group(1), html.escape(q, quote=True)), a, count=1)

    s = re.sub(r'<article class="pc".*?</article>', card, t, flags=re.S)
    if s != t:
        open(p, 'w', encoding='utf-8').write(s)
    print('roma: player pages %d, cards %d' % (n_page, n_card))


if __name__ == '__main__':
    main()
