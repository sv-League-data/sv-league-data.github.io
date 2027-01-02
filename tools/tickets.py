"""観戦ガイド・チケット発売日ページ（tickets.html）と、各ページからの動線を作る。

  python3 tools/tickets.py            # チケットVから取り直してから作る（tools/tickets_fetch.py）
  python3 tools/tickets.py --no-fetch # 保存済みの tickets/data.json だけで作る

match_build.py の最後から毎回呼ばれる（何度実行しても同じ結果）。作るもの:
- tickets.html の <!--tk-soon-->…<!--/tk-soon-->（これから発売）、<!--tk-onsale-->（発売中）、<!--tk-teams-->（チーム別）
  （男女の切り替えボタンは tickets.html に手で書いてあり、ここで付ける data-g / data-only の印を見て CSS で出し分ける）
- トップ・男子・女子ページの「配信・放送」の帯の下の <!--tk-->…<!--/tk-->（次に発売されるチケットと発売日一覧へのリンク）
- チームページの「次の試合」欄の帯の下の <!--tk-->…<!--/tk-->（そのチームの次の発売と、発売日一覧のチーム欄へのリンク）
- 試合前データ（games/<id>.html のプレビュー）の見出し欄の <!--tk-->…<!--/tk-->（発売日・状態とチケットVへのリンク）
発売日は、チケットVに販売情報が出ている試合はチケットVの販売期間、まだ出ていない試合は tools/tickets_manual.json（クラブ発表）を使う。
"""
import datetime
import html
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TV = 'https://ticket-v.jp'
WD = '月火水木金土日'
LG = (('men', '男子'), ('women', '女子'))
SOON_DAYS = 31     # 「これから発売」に出す期間
ONSALE_DAYS = 14   # 「発売中」に出す試合の期間
GAME_HOURS = 3     # 結果がまだ入っていなくても、開始からこの時間が過ぎたら終わった試合とみなす


def rd(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f:
        return f.read()


def wr(p, t):
    with open(os.path.join(ROOT, p), 'w', encoding='utf-8') as f:
        f.write(t)


def esc(s):
    return html.escape(s, quote=True)


def now_jst():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)


def dt(s):
    return datetime.datetime.fromisoformat(s) if s else None


def jd(d, time=True):
    s = '%d/%d(%s)' % (d.month, d.day, WD[d.weekday()])
    return s + (' %d:%02d' % (d.hour, d.minute) if time and isinstance(d, datetime.datetime) else '')


def nk(s):
    return re.sub(r'[\s・]', '', unicodedata.normalize('NFKC', s))


def teams():
    """{code: (略称, 正式名, 'men'/'women', 男子・女子ページでの並び順＝順位表の順)}"""
    short, full, lg, order = {}, {}, {}, {}
    for g in ('men', 'women'):
        for c, s in re.findall(r'<a href="teams/(\w+)\.html">([^<]+)</a>', rd(g + '.html')):
            s = html.unescape(s)
            if c not in short or len(s) < len(short[c]):
                short[c] = s
            lg[c] = g
            order.setdefault(c, len(order))
    # 直近・次の試合欄に出ていないチームは略称が拾えないので、predict/games.json の略称で補う
    try:
        for x in json.loads(rd('predict/games.json'))['games']:
            for c, s in ((x['h'], x['hn']), (x['a'], x['an'])):
                if c not in short or len(s) < len(short[c]):
                    short[c] = s
    except FileNotFoundError:
        pass
    for f in os.listdir(os.path.join(ROOT, 'teams')):
        if f.endswith('.html'):
            m = re.search(r'<h1>(.*?)</h1>', rd('teams/' + f), re.S)
            full[f[:-5]] = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else f[:-5]
    return {c: (short.get(c, full[c]), full[c], lg.get(c, ''), order.get(c, 99)) for c in full}


def summarize(g, man, now):
    """1試合の発売情報 {fc, gen, state, src}。state: 予定 / 先行中 / 発売中 / 終了 / 未発表"""
    ws = g.get('windows') or []
    fc = gen = None
    gen_ws = []
    for w in ws:
        t = w['title']
        if 'リセール' in t or '駐車' in t or 'リセール' in w['kind']:
            continue
        s = dt(w['start'])
        if w['kind'].startswith('一般'):
            gen_ws.append(w)
            gen = min(gen, s) if gen else s
        elif 'ファンクラブ' in w['kind'] or '先行' in w['kind'] or '先行' in t:
            fc = min(fc, s) if fc else s
    src = 'tv' if (fc or gen) else ''
    if not src and man:
        fc, gen, src = dt(man.get('fc')), dt(man.get('gen')), 'club'
    if not src:
        return {'fc': None, 'gen': None, 'state': '未発表', 'src': ''}
    first = min(x for x in (fc, gen) if x)
    if now < first:
        st = '予定'
    elif gen and now < gen:
        st = '先行中'
    elif gen_ws and all(w['state'] == '終了' or (w['end'] and dt(w['end']) < now) for w in gen_ws):
        st = '終了'
    else:
        st = '発売中'
    return {'fc': fc, 'gen': gen, 'state': st, 'src': src}


def finished_ids():
    """公式の結果が入っている試合のID（games/season.json は tickets.py の前に h2h.py が更新する）"""
    try:
        season = json.loads(rd('games/season.json'))
    except (OSError, ValueError):
        return set()
    return {g['id'] for lg in ('men', 'women') for gs in season.get(lg, {}).values() for g in gs
            if g.get('id') and g.get('hs') and g.get('as_')}


def is_over(gid, g, done, now):
    """終わった試合か。チケットVは試合が終わると販売枠を消すので、載せたままだと「未発表」と誤って出る"""
    if gid in done:
        return True
    return bool(g.get('time')) and now >= dt('%sT%s' % (g['date'], g['time'].zfill(5))) + datetime.timedelta(hours=GAME_HOURS)


def load(now):
    data = json.loads(rd('tickets/data.json'))
    man = {}
    try:
        man = {m['id']: m for m in json.loads(rd('tools/tickets_manual.json')).get('games', [])}
    except (OSError, ValueError):
        pass
    T = teams()
    byname = {nk(v[1]): c for c, v in T.items()}
    out = []
    today = now.date().isoformat()
    done = finished_ids()
    for gid, g in data['games'].items():
        if g['date'] < today or g['home'] not in T or is_over(gid, g, done, now):
            continue
        x = dict(g, id=gid, away_code=byname.get(nk(g['away']), ''))
        x.update(summarize(g, man.get(gid), now))
        x['d'] = datetime.date.fromisoformat(g['date'])
        out.append(x)
    out.sort(key=lambda x: (x['date'], x.get('time', ''), x['home']))
    return out, T, data.get('updated', '')


def tname(T, c, fallback=''):
    return T[c][0] if c in T else fallback


def card(x, T, p=''):
    """試合を「ホーム vs アウェイ」の短い表記で"""
    a = tname(T, x['away_code'], x['away'])
    return '<a href="%steams/%s.html">%s</a> vs %s' % (p, x['home'], esc(T[x['home']][0]),
                                                      ('<a href="%steams/%s.html">%s</a>' % (p, x['away_code'], esc(a))) if x['away_code'] else esc(a))


def tv_link(x, label='チケットV'):
    return '<a href="%s/ticket/?id=%s" rel="noopener">%s</a>' % (TV, x['id'], label)


def state_html(x):
    st = x['state']
    if st == '発売中':
        return '<b class="tk-on">発売中</b>'
    if st == '先行中':
        return '<b class="tk-fc">FC先行中</b>'
    return '<span class="mute">%s</span>' % st


def events(games, now, days):
    """これから始まる販売（FC先行・一般発売）[(datetime, 種別, 試合)]"""
    end = now + datetime.timedelta(days=days)
    ev = []
    for x in games:
        for k, label in (('fc', 'FC先行'), ('gen', '一般発売')):
            if x[k] and now <= x[k] <= end:
                ev.append((x[k], label, x))
    ev.sort(key=lambda e: (e[0], e[1] != 'FC先行', e[2]['date'], e[2]['home']))
    return ev


def group_events(ev):
    """同じクラブ・同じ発売日時・同じ種別の試合（GAME1・GAME2など）を1行にまとめる"""
    rows = []
    for t, label, x in ev:
        if rows and rows[-1][0] == t and rows[-1][1] == label and rows[-1][2][0]['home'] == x['home']:
            rows[-1][2].append(x)
        else:
            rows.append((t, label, [x]))
    return rows


def days_of(xs):
    return '・'.join(jd(x['d'], False) for x in xs)


def lg_attr(T, xs):
    """男女切り替え用の印。xs（試合の並び）が男子だけ・女子だけなら data-g を付ける（混ざっていれば付けない＝常に表示）"""
    gs = {T[x['home']][2] for x in xs}
    return ' data-g="%s"' % gs.pop() if len(gs) == 1 else ''


def none_html(games, T, text):
    """片方だけ0件のとき、その側に切り替えた場合だけ出す文（data-only）。text の %s に 男子 / 女子 が入る"""
    has = {T[x['home']][2] for x in games}
    return ''.join('<p class="mute" data-only="%s">%s</p>' % (g, text % gl) for g, gl in LG if g not in has)


def soon_html(games, T, now):
    rows = group_events(events(games, now, SOON_DAYS))
    if not rows:
        return '<p class="mute">これから%d日以内に発売が始まるチケットはありません。</p>' % SOON_DAYS
    out, cur = none_html([xs[0] for _, _, xs in rows], T, '%%sで、これから%d日以内に発売が始まるチケットはありません。' % SOON_DAYS), None
    for t, label, xs in rows:
        day = t.date()
        if day != cur:
            if cur:
                out += '</ul></div>'
            cur = day
            out += '<div%s><h3 class="day">%d月%d日(%s)</h3><ul class="tk-list">' % (
                lg_attr(T, [r[2][0] for r in rows if r[0].date() == day]), day.month, day.day, WD[day.weekday()])
        x = xs[0]
        out += '<li%s><span class="tk-when">%d:%02d<b class="%s">%s</b></span><span class="tk-what"><b>%s</b><small>%s ・ %s</small></span>%s</li>' % (
            lg_attr(T, xs), t.hour, t.minute, 'tk-fc' if label == 'FC先行' else 'tk-on', label, card(x, T), days_of(xs), esc(x['venue']), tv_link(x))
    return out + '</ul></div>'


def onsale_html(games, T, now):
    end = (now + datetime.timedelta(days=ONSALE_DAYS)).date()
    xs = [x for x in games if x['d'] <= end]
    if not xs:
        return '<p class="mute">これから%d日以内の試合はありません。</p>' % ONSALE_DAYS
    out = none_html(xs, T, '%%sで、これから%d日以内の試合はありません。' % ONSALE_DAYS)
    out += '<div class="scroll"%s><table class="tbl tk-tbl"><thead><tr><th>試合日</th><th>試合</th><th class="hide">会場</th><th>一般発売</th><th>状態</th><th></th></tr></thead><tbody>' % lg_attr(T, xs)
    for x in xs:
        out += '<tr%s><td>%s%s</td><td class="tm">%s</td><td class="hide">%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            lg_attr(T, [x]), jd(x['d'], False), (' ' + x['time']) if x.get('time') else '', card(x, T), esc(x['venue']),
            jd(x['gen']) if x['gen'] else '-', state_html(x), tv_link(x, '購入'))
    return out + '</tbody></table></div>'


def teams_html(games, T, now, club_pages):
    out = ''
    for g, gl in LG:
        out += '<div data-g="%s"><h3 class="lg">%s</h3>' % (g, gl)
        for c in sorted([c for c in T if T[c][2] == g], key=lambda c: T[c][3]):
            mine = [x for x in games if x['home'] == c]
            nxt = next((e for e in events(mine, now, 400)), None)
            sub = ('次の発売 %s %s' % (jd(nxt[0]), nxt[1])) if nxt else ('発売中の試合あり' if any(x['state'] in ('発売中', '先行中') for x in mine) else '発売日は未発表')
            out += '<details class="tk-team" id="t-%s"><summary><b>%s</b> <small>ホーム%d試合 ・ %s</small></summary>' % (c, esc(T[c][1]), len(mine), sub)
            links = ['<a href="%s/teams/?id=%s" rel="noopener">チケットVのホームゲーム一覧</a>' % (TV, TVID.get(c, ''))]
            if club_pages.get(c):
                links.append('<a href="%s" rel="noopener">クラブのチケット案内</a>' % esc(club_pages[c]))
            links.append('<a href="teams/%s.html">チームページ</a>' % c)
            out += '<p>%s</p>' % ' ・ '.join(links)
            if mine:
                out += '<div class="scroll"><table class="tbl tk-tbl"><thead><tr><th>試合日</th><th>相手</th><th class="hide">会場</th><th>FC先行</th><th>一般発売</th><th>状態</th><th></th></tr></thead><tbody>'
                for x in mine:
                    a = tname(T, x['away_code'], x['away'])
                    out += '<tr><td>%s</td><td class="tm">%s</td><td class="hide">%s</td><td>%s</td><td>%s</td><td>%s%s</td><td>%s</td></tr>' % (
                        jd(x['d'], False), ('<a href="teams/%s.html">%s</a>' % (x['away_code'], esc(a))) if x['away_code'] else esc(a),
                        esc(x['venue']), jd(x['fc']) if x['fc'] else '-', jd(x['gen']) if x['gen'] else '-', state_html(x),
                        '<sup>※</sup>' if x['src'] == 'club' else '', tv_link(x, '購入'))
                out += '</tbody></table></div>'
            out += '</details>'
        out += '</div>'
    return out


def bar(text, href, label):
    return '<!--tk--><aside class="watch tk-bar"><p>%s</p><a class="btn" href="%s">%s</a></aside><!--/tk-->' % (text, href, label)


def put(t, block, anchor):
    """anchor（この文字列の直後）に block を入れる。前回の block は消してから入れ直す"""
    t = re.sub(r'<!--tk-->.*?<!--/tk-->', '', t, flags=re.S)
    i = t.find(anchor)
    if i < 0:
        return t, False
    i += len(anchor)
    return t[:i] + block + t[i:], True


def next_line(games, T, now, p=''):
    ev = group_events(events(games, now, SOON_DAYS))
    if not ev:
        return 'チケットの発売日を全26クラブまとめてチェック'
    t, label, xs = ev[0]
    x = xs[0]
    return '次のチケット発売：%s %s %s vs %s(%s)' % (jd(t), label, esc(T[x['home']][0]), esc(tname(T, x['away_code'], x['away'])), days_of(xs))


def inject(games, T, now):
    n = 0
    WATCH = '<a class="btn" href="https://www.jsports.co.jp/volleyball/" rel="noopener">配信・放送を見る</a></aside>'
    for p in ('index.html', 'men.html', 'women.html'):
        g = {'men.html': 'men', 'women.html': 'women'}.get(p)
        mine = [x for x in games if not g or T[x['home']][2] == g]
        t, ok = put(rd(p), bar(next_line(mine, T, now), 'tickets.html', 'チケット発売日を見る'), WATCH)
        if ok:
            wr(p, t)
            n += 1
    for c in T:
        p = 'teams/%s.html' % c
        mine = [x for x in games if x['home'] == c]
        ev = group_events(events(mine, now, 400))
        if ev:
            t0, label, xs = ev[0]
            line = 'ホームゲームの次のチケット発売：%s %s(%s vs %s)' % (jd(t0), label, days_of(xs), esc(tname(T, xs[0]['away_code'], xs[0]['away'])))
        elif any(x['state'] in ('発売中', '先行中') for x in mine):
            line = 'ホームゲームのチケット発売中'
        else:
            line = 'ホームゲームのチケット発売日'
        t, ok = put(rd(p), bar(line, '../tickets.html#t-%s' % c, '発売日を見る'), WATCH)
        if ok:
            wr(p, t)
            n += 1
    by_id = {x['id']: x for x in games}
    for f in os.listdir(os.path.join(ROOT, 'games')):
        if not f.endswith('.html'):
            continue
        p = 'games/' + f
        t = rd(p)
        if '/ 試合前データ</p>' not in t:
            continue
        x = by_id.get(f[:-5])
        if x:
            info = {'予定': 'FC先行 %s〜 ・ 一般発売 %s〜' % (jd(x['fc']) if x['fc'] else '-', jd(x['gen']) if x['gen'] else '-'),
                    '先行中': 'ファンクラブ先行販売中 ・ 一般発売 %s〜' % (jd(x['gen']) if x['gen'] else '-'),
                    '発売中': '発売中', '終了': 'チケットVでの販売は終了(当日券は会場で確認)', '未発表': '発売日は未発表'}[x['state']]
            blk = '<!--tk--><p class="tk-line">チケット：%s ・ %s ・ <a href="../tickets.html">発売日一覧・観戦ガイド</a></p><!--/tk-->' % (
                info, tv_link(x, 'チケットVで見る'))
        else:
            blk = '<!--tk--><p class="tk-line"><a href="../tickets.html">チケット発売日一覧・観戦ガイド</a></p><!--/tk-->'
        t2, ok = put(t, blk, '勝敗予想に参加する</a></p>')
        if ok and t2 != t:
            wr(p, t2)
            n += 1
    return n


def region(t, name, body):
    return re.sub(r'(<!--%s-->).*?(<!--/%s-->)' % (name, name), lambda m: m.group(1) + body + m.group(2), t, count=1, flags=re.S)


TVID = {}


def build(fetch=True):
    global TVID
    import tickets_fetch as TF
    TVID = TF.TV
    if fetch:
        TF.main()
    now = now_jst()
    games, T, updated = load(now)
    clubs = json.loads(rd('tools/tickets_clubs.json'))
    t = rd('tickets.html')
    t = region(t, 'tk-soon', soon_html(games, T, now))
    t = region(t, 'tk-onsale', onsale_html(games, T, now))
    t = region(t, 'tk-teams', teams_html(games, T, now, clubs))
    u = dt(updated) if updated else now
    t = re.sub(r'(<!--tk-date-->).*?(<!--/tk-date-->)', lambda m: m.group(1) + '%d月%d日 %d:%02d' % (u.month, u.day, u.hour, u.minute) + m.group(2), t)
    t = re.sub(r'データは\d+月\d+日時点の公開記録', 'データは%d月%d日時点の公開記録' % (now.month, now.day), t)
    wr('tickets.html', t)
    n = inject(games, T, now)
    print('tickets: %d games, %d sales in %d days, linked on %d pages' % (len(games), len(events(games, now, SOON_DAYS)), SOON_DAYS, n))
    return 'tickets.html'


if __name__ == '__main__':
    build(fetch='--no-fetch' not in sys.argv)
