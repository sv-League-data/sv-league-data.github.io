#!/usr/bin/env python3
"""検索・SNS向けのメタ情報を全ページに入れる（何度実行しても同じ結果）。

- ogp/ に共有用画像（1200x630、黒×金）を作る
    ogp/site.png … トップ・その他のページ
    ogp/men.png / women.png / players.png / predict.png / men-stats.png / women-stats.png
    ogp/teams/<チーム>.png、ogp/players/<選手>.png
- 各ページの head に og:image と twitter:card(summary_large_image) を入れる
- 構造化データ（JSON-LD: パンくず、選手=Person、チーム=SportsTeam、トップ=WebSite）を
  `<!--ld-->…<!--/ld-->` の間に入れる

使い方: リポジトリのルートで `python3 tools/seo_build.py`
画像を作り直さずメタだけ直す: `--no-images`
必要なもの: Python 3 と Pillow。初回だけフォントを ~/.cache/sv-sns-fonts に取得する。
"""
import glob
import html
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://svdataleague.com/'
SITE_NAME = 'SVリーグ ファンデータ'

# ---------- fonts（sns.py と同じ） ----------
FDIR = os.path.join(os.path.expanduser('~'), '.cache', 'sv-sns-fonts')
FONTS = {
    'jp': 'ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf',
    'num': 'ofl/barlowcondensed/BarlowCondensed-ExtraBold.ttf',
}


def font_path(k):
    p = os.path.join(FDIR, k + '.ttf')
    if not os.path.exists(p):
        os.makedirs(FDIR, exist_ok=True)
        urllib.request.urlretrieve('https://raw.githubusercontent.com/google/fonts/main/' + FONTS[k], p)
    return p


_FC = {}


def F(size, w=700, num=False):
    from PIL import ImageFont
    key = (size, w, num)
    if key not in _FC:
        f = ImageFont.truetype(font_path('num' if num else 'jp'), size)
        if not num:
            f.set_variation_by_axes([w])
        _FC[key] = f
    return _FC[key]


W, H = 1200, 630
BG = (12, 12, 12)
LINE = (44, 44, 44)
INK = (243, 241, 236)
MUTE = (168, 164, 155)
GOLD = (201, 173, 106)
GOLD2 = (216, 191, 127)


def fit(d, text, maxw, size, w=900):
    while size > 20 and d.textlength(text, font=F(size, w)) > maxw:
        size -= 2
    return F(size, w)


def card(path, kicker, title, sub='', chips=()):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=GOLD)
    d.text((64, 50), 'SV', font=F(56, num=True), fill=INK)
    x = 64 + d.textlength('SV', font=F(56, num=True)) + 6
    d.text((x, 50), 'DATA', font=F(56, num=True), fill=GOLD)
    if kicker:
        d.text((W - 64, 66), kicker, font=fit(d, kicker, 640, 30, 700), fill=MUTE, anchor='ra')
    y = 200 if chips else 230
    d.text((64, y), title, font=fit(d, title, W - 128, 96), fill=INK)
    d.rectangle([64, y + 146, 184, y + 152], fill=GOLD)
    y += 180
    if sub:
        d.text((64, y), sub, font=fit(d, sub, W - 128, 34, 700), fill=MUTE)
        y += 60
    cx = 64
    for c in chips:
        f = F(34, 900)
        tw = d.textlength(c, font=f)
        d.rounded_rectangle([cx, y, cx + tw + 40, y + 60], radius=30, outline=GOLD, width=3)
        d.text((cx + 20, y + 30), c, font=f, fill=GOLD2, anchor='lm')
        cx += tw + 56
    d.line([64, H - 92, W - 64, H - 92], fill=LINE, width=2)
    d.text((64, H - 70), SITE.replace('https://', '').rstrip('/'), font=F(30, 700), fill=GOLD2)
    d.text((W - 64, H - 64), '非公式ファンサイト｜データ：SV.LEAGUE公式記録より', font=F(22, 400), fill=MUTE, anchor='ra')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.quantize(64, method=Image.Quantize.MEDIANCUT).save(path)  # 減色して軽くする


# ---------- page parsing ----------
def text_of(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def meta(src, attr):
    m = re.search(r'<meta %s content="([^"]*)"' % re.escape(attr), src)
    return html.unescape(m.group(1)) if m else ''


def title_of(src):
    m = re.search(r'<title>(.*?)</title>', src, re.S)
    return text_of(m.group(1)) if m else SITE_NAME


def player_info(src):
    src = re.sub(r'<p class="roma"[^>]*>.*?</p><!--/roma-->', '', src)  # 名前の下のローマ字（player_roma.py）は飛ばす
    h1 = re.search(r'<h1>(.*?)</h1>\s*<p>(.*?)</p>', src, re.S)
    name = text_of(re.sub(r'<span class="tag[^"]*">.*?</span>', '', h1.group(1)))  # 「内定」などの札は除く
    parts = [p.strip() for p in text_of(h1.group(2)).split('・')]
    stats = dict((text_of(k), text_of(v)) for k, v in re.findall(
        r'<div><small>(.*?)</small><b>(.*?)</b></div>', src.split('class="stat-row"', 1)[1].split('</div></div>', 1)[0] + '</div>'))
    crumb = re.search(r'class="crumb">.*?<a href="\.\./(teams/\w+\.html)">(.*?)</a>', src)
    return name, parts, stats, crumb


def team_name(src):
    m = re.search(r'<h1>(.*?)</h1>', src, re.S)
    return text_of(m.group(1)) if m else title_of(src).split(' ')[0]


def league_of(src, path):
    d = meta(src, 'name="description"')
    if 'SVリーグ女子' in d or os.path.basename(path).startswith('w') and '/players/' in path:
        return 'SVリーグ女子'
    if 'SVリーグ男子' in d or os.path.basename(path).startswith('m') and '/players/' in path:
        return 'SVリーグ男子'
    return ''


SECTION = {
    'index.html': ('site', '2026-27シーズン', SITE_NAME, '順位表・日程・結果・スタッツ・選手名鑑'),
    'men.html': ('men', 'SVリーグ男子', '男子 順位表・日程・結果', '最新の順位と今週の試合'),
    'women.html': ('women', 'SVリーグ女子', '女子 順位表・日程・結果', '最新の順位と今週の試合'),
    'men-stats.html': ('men-stats', 'SVリーグ男子', '男子 スタッツランキング', '得点・アタック・サーブ・ブロック ほか'),
    'women-stats.html': ('women-stats', 'SVリーグ女子', '女子 スタッツランキング', '得点・アタック・サーブ・ブロック ほか'),
    'players.html': ('players', '2026-27シーズン', '選手名鑑', '全登録選手のプロフィールと成績'),
    'predict.html': ('predict', 'ファン参加', '勝敗予想', '的中率をファン同士で競おう'),
    'compare.html': ('compare', '2026-27シーズン', '選手比較', '2人の選手のスタッツを並べて比べよう'),
    'sim.html': ('sim', 'ファン参加', '順位シミュレーター', '試合結果を選んで順位を予想しよう'),
    'tickets.html': ('tickets', '観戦ガイド', 'チケット発売日まとめ', '全26クラブのホームゲームの発売日'),
    'quiz.html': ('quiz', 'ファン参加', 'SVリーグ選手クイズ', '4択10問であなたのSV知識レベルを判定'),
}


def crumbs_ld(items):
    return {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + u}
        for i, (n, u) in enumerate(items)]}


def build(rel, src, images):
    """returns (og image rel path, list of JSON-LD objects)"""
    path = os.path.join(ROOT, rel)
    url = SITE + rel
    lds = []
    if rel.startswith('players/'):
        pid = os.path.splitext(os.path.basename(rel))[0]
        name, parts, stats, crumb = player_info(src)
        team = parts[0] if parts else ''
        lg = league_of(src, path)
        img = 'ogp/players/%s.png' % pid
        if images:
            chips = [stats[k] for k in ('背番号', 'ポジション', '身長') if stats.get(k)]
            card(os.path.join(ROOT, img), lg, name, team, chips)
        person = {'@type': 'Person', 'name': name, 'url': url}
        if stats.get('身長', '').endswith('cm'):
            person['height'] = {'@type': 'QuantitativeValue', 'value': int(re.sub(r'\D', '', stats['身長'])), 'unitCode': 'CMT'}
        if stats.get('国籍'):
            person['nationality'] = {'@type': 'Country', 'name': stats['国籍']}
        if crumb:
            person['memberOf'] = {'@type': 'SportsTeam', 'name': text_of(crumb.group(2)), 'url': SITE + crumb.group(1), 'sport': 'バレーボール'}
        lds.append(person)
        items = [('ホーム', 'index.html'), ('選手名鑑', 'players.html')]
        if crumb:
            items.append((text_of(crumb.group(2)), crumb.group(1)))
        items.append((name, rel))
        lds.append(crumbs_ld(items))
    elif rel.startswith('teams/'):
        code = os.path.splitext(os.path.basename(rel))[0]
        name = team_name(src)
        lg = league_of(src, path)
        img = 'ogp/teams/%s.png' % code
        if images:  # 順位は毎日変わるので画像には入れない
            card(os.path.join(ROOT, img), lg, name, '成績・順位・日程・選手一覧')
        lds.append({'@type': 'SportsTeam', 'name': name, 'sport': 'バレーボール', 'url': url,
                    'memberOf': {'@type': 'SportsOrganization', 'name': 'SV.LEAGUE ' + ('WOMEN' if '女子' in lg else 'MEN')}})
        page = 'women.html' if '女子' in lg else 'men.html'
        lds.append(crumbs_ld([('ホーム', 'index.html'), (lg or 'SVリーグ', page), (name, rel)]))
    elif rel in SECTION:
        key, kicker, t, sub = SECTION[rel]
        img = 'ogp/%s.png' % key
        if images:
            card(os.path.join(ROOT, img), kicker, t, sub)
        if rel == 'index.html':
            lds.append({'@type': 'WebSite', 'name': SITE_NAME, 'url': SITE, 'inLanguage': 'ja'})
        else:
            lds.append(crumbs_ld([('ホーム', 'index.html'), (t, rel)]))
    else:
        img = 'ogp/site.png'
    return img, lds


def patch(src, img, lds):
    head, rest = src.split('</head>', 1)
    head = re.sub(r'\n?<meta property="og:image"[^>]*>', '', head)
    head = re.sub(r'\n?<meta property="og:image:(width|height|alt)"[^>]*>', '', head)
    head = re.sub(r'\n?<!--ld-->.*?<!--/ld-->', '', head, flags=re.S)
    head = head.replace('<meta name="twitter:card" content="summary">', '<meta name="twitter:card" content="summary_large_image">')
    tags = '<meta property="og:image" content="%s%s"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">' % (SITE, img)
    head = re.sub(r'(<meta name="twitter:card"[^>]*>)', lambda m: m.group(1) + '\n' + tags, head, count=1)
    if tags not in head:
        head = head.rstrip('\n') + '\n' + tags + '\n'
    if lds:
        data = lds[0] if len(lds) == 1 else {'@graph': lds}
        data = dict({'@context': 'https://schema.org'}, **data)
        js = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
        block = '<!--ld--><script type="application/ld+json">%s</script><!--/ld-->' % js
        head = head.replace('<script src="/site.js" defer>', block + '\n<script src="/site.js" defer>', 1) \
            if '<script src="/site.js" defer>' in head else head.rstrip('\n') + '\n' + block + '\n'
    return head + '</head>' + rest


def main():
    images = '--no-images' not in sys.argv
    pages = sorted(glob.glob(os.path.join(ROOT, '*.html')) + glob.glob(os.path.join(ROOT, 'teams', '*.html'))
                   + glob.glob(os.path.join(ROOT, 'players', '*.html')))
    if images:
        card(os.path.join(ROOT, 'ogp', 'site.png'), '2026-27シーズン', SITE_NAME, '順位表・日程・結果・スタッツ・選手名鑑')
    changed = 0
    for p in pages:
        rel = os.path.relpath(p, ROOT).replace(os.sep, '/')
        with open(p, encoding='utf-8') as f:
            src = f.read()
        if '</head>' not in src or rel.endswith(('-results.html', '-more.html')) or rel == 'best7.html':  # match_build.py が作るページ
            continue
        img, lds = build(rel, src, images)
        out = patch(src, img, lds)
        if out != src:
            with open(p, 'w', encoding='utf-8') as f:
                f.write(out)
            changed += 1
    print('seo: %d pages, %d changed' % (len(pages), changed))


if __name__ == '__main__':
    main()
