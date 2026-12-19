#!/usr/bin/env python3
"""選手名鑑（players.html）と選手ページ（players/*.html）に、選手本人のインスタ・Xを載せる。

データは tools/player_sns.json（選手ID → instagram / x のユーザー名と出典URL）。
なりすましを避けるため、チーム公式サイトの選手紹介に載っているアカウントだけを入れる。

何度実行しても同じ結果になる（前回入れたSNS欄を消してから入れ直す）。
毎日の更新（update.py / player_ranks.py）はSNS欄に触らないが、
選手ページを作り直したときや JSON を直したときは、リポジトリのルートで
`python3 tools/player_sns.py` を実行する。
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

IG_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" '
          'stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" '
          'stroke-width="2"/><circle cx="17.5" cy="6.5" r="1.3" fill="currentColor"/></svg>')
X_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 3h3.1l-6.8 7.7L22 21h-6.2l-4.9-6.3L5.3 21'
         'H2.2l7.2-8.3L2 3h6.4l4.4 5.8zm-1.1 16.2h1.7L7.4 4.7H5.6z"/></svg>')


def links(e):
    a = []
    if e.get('instagram'):
        u = e['instagram']
        a.append('<a class="ig" href="https://www.instagram.com/%s/" target="_blank" rel="noopener" '
                 'aria-label="Instagram @%s">%s<span>@%s</span></a>' % (u, u, IG_SVG, html.escape(u)))
    if e.get('x'):
        u = e['x']
        a.append('<a class="xx" href="https://x.com/%s" target="_blank" rel="noopener" '
                 'aria-label="X @%s">%s<span>@%s</span></a>' % (u, u, X_SVG, html.escape(u)))
    return ''.join(a)


def main():
    data = json.load(open(os.path.join(ROOT, 'tools', 'player_sns.json'), encoding='utf-8'))
    n_page = 0
    for f in sorted(os.listdir(os.path.join(ROOT, 'players'))):
        if not f.endswith('.html'):
            continue
        pid = f[:-5]
        p = os.path.join(ROOT, 'players', f)
        t = open(p, encoding='utf-8').read()
        s = re.sub(r'<div class="sns">.*?</div><!--/sns-->', '', t, flags=re.S)
        e = data.get(pid)
        if e and links(e):
            blk = ('<div class="sns">%s<p class="src">SNSの出典: <a href="%s" rel="noopener">チーム公式</a></p></div><!--/sns-->'
                   % (links(e), html.escape(e['source'], quote=True)))
            # ヒーロー（band）の最後、</div></section> の直前に入れる
            i = s.find('<section class="band">')
            j = s.find('</div></section>', i)
            if i < 0 or j < 0:
                raise SystemExit('band not found: ' + f)
            s = s[:j] + blk + s[j:]
            n_page += 1
        if s != t:
            open(p, 'w', encoding='utf-8').write(s)

    p = os.path.join(ROOT, 'players.html')
    t = open(p, encoding='utf-8').read()
    n_card = 0

    def card(m):
        nonlocal n_card
        a = re.sub(r'<p class="sns">.*?</p>', '', m.group(0), flags=re.S)
        mm = re.search(r'href="players/(\w+)\.html"', a)
        e = data.get(mm.group(1)) if mm else None
        if not e or not links(e):
            return a
        blk = '<p class="sns">%s</p>' % links(e)
        # スタッツの <ul> は update.py が末尾に付け直すので、その前に置く
        k = a.find('<ul>')
        k = k if k >= 0 else len(a) - len('</article>')
        n_card += 1
        return a[:k] + blk + a[k:]

    s = re.sub(r'<article class="pc".*?</article>', card, t, flags=re.S)
    if s != t:
        open(p, 'w', encoding='utf-8').write(s)
    print('sns: player pages %d, cards %d' % (n_page, n_card))


if __name__ == '__main__':
    main()
