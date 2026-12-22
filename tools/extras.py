"""match_build.py から毎回呼ぶ追加の集計とページ。
- player_games: 選手ページの「試合ごとの成績」（<!--games-->…<!--/games-->）
- cs_sim: 残り試合のシミュレーション。各チームのCS進出確率と、これからの試合の「勝てば/負ければ」のCS進出確率（プレビュー用）
- model_log / predict_scores: これからの試合に対するサイトの予想を試合前に固定して保存し（predict/model.json）、
  終わった試合で「サイトの予想」と「みんなの予想(多数決)」の的中率を勝敗予想ページ（<!--model-->…<!--/model-->）に出す
- more_rankings: 保存済みの試合記録から作る追加ランキング（men-more.html / women-more.html）
"""
import datetime
import json
import math
import os
import random
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOTAL = {'men': 44, 'women': 38}
AD = '\n\n<aside class="ad" aria-label="広告"></aside>'


# ---------- 選手ページ：試合ごとの成績 ----------
def player_games(rd, wr, esc, ply_games, WD):
    """ply_games: {pid: [(date, gid, 相手の略称, 'ホーム/アウェイ', 勝敗, セット, 得点, 打数, 決定, ミス, ブロック, エース, 評価), ...]}"""
    n = 0
    for f in sorted(os.listdir(os.path.join(ROOT, 'players'))):
        if not f.endswith('.html'):
            continue
        pid = f[:-5]
        rel = 'players/' + f
        t = re.sub(r'\n?<!--games-->.*?<!--/games-->', '', rd(rel), flags=re.S)
        rows = sorted(ply_games.get(pid, []), reverse=True)
        if rows and AD in t:
            vals = [r[12] for r in rows if r[12] is not None]
            pts = [r[6] for r in rows]
            body = '<section><div class="wrap"><h2>試合ごとの成績</h2><p class="lead">このサイトに記録がある今季%d試合 ・ 平均%.1f得点 ・ 平均評価%s(<a href="../best7.html#rating">評価の計算方法</a>)。新しい順に最大10試合。</p>' % (
                len(rows), sum(pts) / len(pts), ('%.1f' % (sum(vals) / len(vals))) if vals else '-')
            body += '<div class="scroll"><table class="tbl"><tr><th>日付</th><th>相手</th><th class="n">結果</th><th class="n">得点</th><th class="n">評価</th><th class="n hide">アタック</th><th class="n hide">ブロック</th><th class="n hide">エース</th></tr>'
            for r in rows[:10]:
                d = r[0]
                body += '<tr><td>%d/%d(%s)</td><td>%s</td><td class="n"><a href="../games/%s.html">%s %s</a></td><td class="n v"><b>%d</b></td><td class="n">%s</td><td class="n hide">%s</td><td class="n hide">%d</td><td class="n hide">%d</td></tr>' % (
                    d.month, d.day, WD[d.weekday()], esc(r[2]), r[1], r[4], r[5], r[6], ('%.1f' % r[12]) if r[12] is not None else '-',
                    ('%d/%d' % (r[8], r[7])) if r[7] else '-', r[10], r[11])
            body += '</table></div></div></section>'
            t = t.replace(AD, '\n<!--games-->' + body + '<!--/games-->' + AD, 1)
        if wr(rel, t):
            n += 1
    return n


# ---------- 残り試合のシミュレーション ----------
def cs_sim(st_all, upcoming, n=4000, seed=20261219):
    """st_all: {g: [{'code','conf','gp','w','l','pt','sw','sl'}]}, upcoming: {g: [(id, hc, ac)]}
    戻り値: (team_p {code: CS進出確率}, game_p {id: (ホーム勝ちのときのホームCS率, ホーム負け, アウェイ勝ち, アウェイ負け)})"""
    R = random.Random(seed)
    team_p, game_p = {}, {}
    for g, rows in st_all.items():
        if not rows:
            continue
        idx = {r['code']: i for i, r in enumerate(rows)}
        k = len(rows)
        L = [math.log((r['sw'] + 10) / (r['sl'] + 10)) for r in rows]
        known = [(gid, idx[h], idx[a]) for gid, h, a in upcoming.get(g, []) if h in idx and a in idx]
        left = [max(0, TOTAL[g] - r['gp']) for r in rows]
        for _, h, a in known:
            left[h] -= 1
            left[a] -= 1
        left = [max(0, x) for x in left]
        cs = [0] * k
        cond = {gid: [0, 0, 0, 0, 0, 0, 0, 0] for gid, _, _ in known}  # hw:(home cs, n), hl:(home cs, n), aw.., al..
        for _ in range(n):
            W = [r['w'] for r in rows]
            P = [r['pt'] for r in rows]
            SW = [r['sw'] for r in rows]
            SL = [r['sl'] for r in rows]
            res = {}

            def play(i, j, both):
                q = 1 / (1 + math.exp(L[j] - L[i]))
                a = b = 0
                while a < 3 and b < 3:
                    if R.random() < q:
                        a += 1
                    else:
                        b += 1
                SW[i] += a; SL[i] += b
                if a > b:
                    W[i] += 1; P[i] += 2 if b == 2 else 3
                elif a == 2:
                    P[i] += 1
                if both:
                    SW[j] += b; SL[j] += a
                    if b > a:
                        W[j] += 1; P[j] += 2 if a == 2 else 3
                    elif b == 2:
                        P[j] += 1
                return a > b
            for gid, h, a in known:
                res[gid] = play(h, a, True)
            for i in range(k):
                for _ in range(left[i]):
                    j = R.randrange(k - 1)
                    if j >= i:
                        j += 1
                    play(i, j, False)
            key = lambda i: (-W[i], -P[i], -SW[i] / max(SL[i], 1))
            inn = set()
            if g == 'men':
                inn = set(sorted(range(k), key=key)[:6])
            else:
                rest = []
                for c in set(r['conf'] for r in rows):
                    o = sorted([i for i in range(k) if rows[i]['conf'] == c], key=key)
                    inn |= set(o[:3])
                    rest += o[3:]
                inn |= set(sorted(rest, key=key)[:2])
            for i in inn:
                cs[i] += 1
            for gid, h, a in known:
                c = cond[gid]
                if res[gid]:
                    c[0] += h in inn; c[1] += 1; c[6] += a in inn; c[7] += 1
                else:
                    c[2] += h in inn; c[3] += 1; c[4] += a in inn; c[5] += 1
        for i, r in enumerate(rows):
            team_p[r['code']] = cs[i] / n
        for gid, c in cond.items():
            f = lambda x, y: x / y if y else None
            game_p[gid] = (f(c[0], c[1]), f(c[2], c[3]), f(c[4], c[5]), f(c[6], c[7]))
    return team_p, game_p


# ---------- サイトの予想 vs みんなの予想 ----------
def model_log(rd, wr, probs):
    """probs: {id: ホームが勝つ確率}。まだ記録していない試合だけ足す（試合前の予想を固定するため上書きしない）"""
    p = 'predict/model.json'
    try:
        cur = json.loads(rd(p))
    except Exception:
        cur = {}
    add = {k: round(v, 3) for k, v in probs.items() if k not in cur}
    if add:
        cur.update(add)
        wr(p, json.dumps(cur, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n')
    return cur


def predict_scores(rd, wr, model, done):
    """done: {id: 'h' or 'a'}（勝ったほう）。predict.html に的中率の欄を入れる"""
    try:
        games = {x['id']: x for x in json.loads(rd('predict/games.json')).get('games', [])}
    except Exception:
        games = {}
    m_n = m_hit = f_n = f_hit = 0
    for gid, win in done.items():
        if gid in model:
            m_n += 1
            m_hit += (model[gid] >= 0.5) == (win == 'h')
        v = (games.get(gid) or {}).get('votes') or {}
        if v.get('h', 0) != v.get('a', 0):
            f_n += 1
            f_hit += (v['h'] > v['a']) == (win == 'h')
    t = rd('predict.html')
    t = re.sub(r'\n?<!--model-->.*?<!--/model-->', '', t, flags=re.S)
    pct = lambda a, b: ('%d/%d(%.0f%%)' % (a, b, 100.0 * a / b)) if b else 'まだ試合なし'
    body = ('<section><div class="wrap"><h2>サイトの予想 vs みんなの予想</h2><p class="lead">終わった試合で、どちらがよく当たっているか。'
            'サイトの予想は試合前に今季のセット取得率から計算して固定したもの、みんなの予想は投票の多いほう(同数は除く)。</p>'
            '<div class="scroll"><table class="tbl"><tr><th>予想</th><th class="n">的中</th></tr>'
            '<tr><td>サイトの予想</td><td class="n v"><b>%s</b></td></tr><tr><td>みんなの予想(多数決)</td><td class="n v"><b>%s</b></td></tr></table></div>'
            '<p class="mute">各試合のサイトの予想は、試合前データのページ(「次の試合」の時刻から開けます)で見られます。</p></div></section>') % (pct(m_hit, m_n), pct(f_hit, f_n))
    if AD not in t:
        return False
    t = t.replace(AD, '\n<!--model-->' + body + '<!--/model-->' + AD, 1)
    return wr('predict.html', t)


# ---------- 追加ランキング ----------
MORE = [
    ('pps', '1セットあたりの得点', '得点÷出場セット。', lambda s: s['pts'] / s['sets'], '%.2f', 'sets'),
    ('eff', 'アタック効果率', '(決定−ミス)÷打数。打数が上位の多さ(チームの試合数×5本)以上。', lambda s: (s['ok'] - s['err']) / s['att'] * 100 if s['att'] else None, '%.1f%%', 'att'),
    ('bps', '1セットあたりのブロック', 'ブロック得点÷出場セット。', lambda s: s['blk'] / s['sets'], '%.2f', 'sets'),
    ('aps', '1セットあたりのサービスエース', 'サービスエース÷出場セット。', lambda s: s['ace'] / s['sets'], '%.2f', 'sets'),
    ('rcv', 'サーブレシーブ本数', '受けた本数の合計。', lambda s: s['rcv'], '%d', None),
    ('rat', '平均評価', 'このサイト独自の試合ごとの採点の平均(<a href="best7.html#rating">計算方法</a>)。', lambda s: sum(s['vals']) / len(s['vals']) if s['vals'] else None, '%.2f', 'games'),
]


def more_rankings(wr, head, foot, esc, crumbs_ld, GJ, OG, stats, full, gp):
    """stats: {g: {key: {'name','pid','team','games','sets','pts','att','ok','err','blk','ace','rcv','vals'}}}, gp: {code: 試合数}"""
    rels = []
    for g in ('men', 'women'):
        S = list(stats.get(g, {}).values())
        if not S:
            continue
        rel = '%s-more.html' % g
        title = 'SVリーグ%s もっとランキング(1セットあたり得点・アタック効果率など) | SVリーグ ファンデータ' % GJ[g]
        desc = 'SVリーグ%sの公式ランキングにない項目のランキング。1セットあたりの得点・ブロック・エース、アタック効果率、サーブレシーブ本数、平均評価。' % GJ[g]
        ld = {'@context': 'https://schema.org', '@graph': [crumbs_ld([('ホーム', 'index.html'), (GJ[g], g + '.html'), ('もっとランキング', rel)])]}
        out = head(title, desc, rel, OG[g], ld, prefix='')
        out += ('<section class="band"><div class="wrap"><p class="crumb"><a href="%s.html">%s</a> / <a href="%s-stats.html">スタッツ</a></p><h1>%s もっとランキング</h1>'
                '<p>公式の個人ランキングにない項目を、このサイトに記録がある今季の試合から集計しました。上位20人。対象はチームの試合数の半分以上に出た選手。</p></div></section>\n') % (g, GJ[g], g, GJ[g])
        for key, lab, note, fn, fmt, base in MORE:
            ok = []
            for s in S:
                if s['games'] < max(1, gp.get(s['team'], 0) / 2) or not s['sets']:
                    continue
                if key == 'eff' and s['att'] < gp.get(s['team'], 0) * 5:
                    continue
                v = fn(s)
                if v is not None:
                    ok.append((v, s))
            ok.sort(key=lambda z: -z[0])
            out += '<section id="%s"><div class="wrap"><h2>%s</h2><p class="lead">%s</p><div class="scroll"><table class="tbl rank"><tr><th>#</th><th>選手</th><th class="n">%s</th><th class="n hide">試合</th></tr>' % (key, lab, note, lab)
            prev, rk = None, 0
            for i, (v, s) in enumerate(ok[:20]):
                if v != prev:
                    rk, prev = i + 1, v
                nm = esc(s['name'].replace(' ', ''))
                nm = '<a href="players/%s.html">%s</a>' % (s['pid'], nm) if s['pid'] else nm
                out += '<tr><td><span class="rk">%d</span></td><td class="tm">%s<small><a href="teams/%s.html">%s</a></small></td><td class="n v"><b>%s</b>%s</td><td class="n hide">%d</td></tr>' % (
                    rk, nm, s['team'], esc(full.get(s['team'], s['team'])), fmt % v,
                    '<small class="cnt">%d本中 決定%d・<wbr>ミス%d</small>' % (s['att'], s['ok'], s['err']) if key == 'eff' else '', s['games'])
            out += '</table></div></div></section>\n'
        wr(rel, out + foot(prefix=''))
        rels.append(rel)
    return rels
