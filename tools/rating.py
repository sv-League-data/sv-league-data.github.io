"""試合ごとの選手レーティング（10点満点・6.0が基準）と「今週のベスト6」。

公式の試合記録（games/data/<id>.json の players）だけから計算する。
- アタック: 決定 +0.08、ミス(被ブロック含む) -0.10、効果率(決定−ミス)/打数 が高いほど加点
- ブロック +0.18、サービスエース +0.18、サーブミス -0.05
- サーブレシーブ: 優(Aパス) +0.02、ミス -0.12、8本以上受けたら成功率が高いほど加点
- セッター: 公式記録にトスの数字がないので、出場セットの割合に応じてチームのアタック決定率で加減点
- 勝ったチームは +0.3
4.0〜10.0に収める。出場セットがない選手は付けない。
"""
import datetime
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOTS = [('S', 'セッター', 1), ('OH', 'アウトサイド', 2), ('MB', 'ミドル', 2), ('OP', 'オポジット', 1), ('L', 'リベロ', 1)]


def positions():
    """選手ID -> ポジション(S/OH/MB/OP/L)。選手名鑑のカード（data-p と players/<id>.html のリンク）から読む"""
    t = open(os.path.join(ROOT, 'players.html'), encoding='utf-8').read()
    out = {}
    for m in re.finditer(r'<article class="pc"[^>]*data-p="(\w+)"[^>]*>(?:(?!</article>).)*?href="players/(\w+)\.html"', t):
        out.setdefault(m.group(2), m.group(1))
    return out


def team_kill(lst):
    att = sum(p.get('att', 0) for p in lst)
    return (sum(p.get('att_ok', 0) for p in lst) - sum(p.get('att_err', 0) for p in lst)) / att if att else None


def rate(p, lst, won, pos, total_sets):
    """1人の1試合のレーティング。出場セットがなければ None"""
    if not p.get('sets'):
        return None
    r = 6.0
    att, ok, err = p.get('att', 0), p.get('att_ok', 0), p.get('att_err', 0)
    r += 0.08 * ok - 0.10 * err
    if att >= 5:
        r += 2.0 * ((ok - err) / att - 0.30)  # 効果率(決定−ミス)/打数 がリーグ平均(約30%)より高いほど加点
    r += 0.18 * p.get('blk', 0) + 0.18 * p.get('ace', 0) - 0.05 * p.get('srv_err', 0)
    rcv = p.get('rcv', 0)
    r += 0.02 * p.get('rcv_ex', 0) - 0.12 * p.get('rcv_err', 0)
    if rcv >= 8:
        r += 4.0 * ((p.get('rcv_ex', 0) + 0.5 * p.get('rcv_gd', 0)) / rcv - 0.35)  # サーブレシーブ成功率が平均(約35%)より高いほど加点
    if pos == 'S':
        k = team_kill(lst)
        if k is not None and total_sets:
            r += 5.0 * (k - 0.30) * min(1.0, p['sets'] / total_sets)
    if won:
        r += 0.3
    return round(max(4.0, min(10.0, r)), 1)


def game_ratings(det, hs, as_, P, codes, norm, pos):
    """試合の全選手のレーティング。[(side, 選手名, 選手ID or None, ポジション, 値), ...]"""
    out = []
    total = len(det.get('sets', []))
    for i, side in enumerate(det.get('players', [])[:2]):
        won = (hs > as_) if i == 0 else (as_ > hs)
        for p in side['list']:
            pid = P.get((codes[i], norm(p['name'])))
            ps = pos.get(pid, '')
            v = rate(p, side['list'], won, ps, total)
            if v is not None:
                out.append((i, p['name'], pid, ps, v))
    return out


def weekly(P, norm, pos):
    """保存済みの全試合のレーティングを週(月〜日)ごとに集める。
    戻り値 {g: {週の月曜日: {選手キー: {'name','pid','pos','team','vals':[...]} }}}"""
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'games', 'data', '*.json'))):
        det = json.load(open(f, encoding='utf-8'))
        if 'hc' not in det or len(det.get('players', [])) < 2:
            continue
        hs = sum(1 for s in det['sets'] if int(s.split('-')[0]) > int(s.split('-')[1]))
        as_ = len(det['sets']) - hs
        d = datetime.date.fromisoformat(det['date'])
        mon = d - datetime.timedelta(days=d.weekday())
        wk = out.setdefault(det['g'], {}).setdefault(mon, {})
        codes = [det['hc'], det['ac']]
        stat = {(i, p['name']): p for i, side in enumerate(det['players'][:2]) for p in side['list']}
        for i, name, pid, ps, v in game_ratings(det, hs, as_, P, codes, norm, pos):
            k = pid or (codes[i], norm(name))
            e = wk.setdefault(k, {'name': name, 'pid': pid, 'pos': ps, 'team': codes[i], 'vals': [], 'att': 0, 'rcv': 0, 'sets': 0})
            e['vals'].append(v)
            p = stat.get((i, name), {})
            for f in ('att', 'rcv', 'sets'):
                e[f] += p.get(f, 0) or 0
    return out


# ベスト6（リベロを含めて7人）に選ぶための最低限のプレー量（出場1試合あたり）。
# 途中出場で数本だけ打って高評価になった選手を外すため。
MIN_PER_GAME = {'OH': ('att', 8), 'OP': ('att', 8), 'MB': ('att', 4), 'L': ('rcv', 8), 'S': ('sets', 2)}


def eligible(e):
    f, n = MIN_PER_GAME.get(e['pos'], ('sets', 0))
    return e.get(f, 0) >= n * len(e['vals'])


def best7(players):
    """1週間分の選手から、S1・OH2・MB2・OP1・L1 を平均レーティングの高い順に選ぶ（ベスト6＋リベロ）。
    プレー量が MIN_PER_GAME に届かない選手は選ばない"""
    rows = []
    for code, label, n in SLOTS:
        c = [e for e in players.values() if e['pos'] == code and eligible(e)]
        c.sort(key=lambda e: (-sum(e['vals']) / len(e['vals']), -len(e['vals']), e['name']))
        for e in c[:n]:
            rows.append((label, e, sum(e['vals']) / len(e['vals'])))
    return rows
