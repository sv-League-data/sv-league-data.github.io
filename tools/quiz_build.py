#!/usr/bin/env python3
"""選手クイズ(quiz.html)の問題 quiz.json を players.html の選手カードから作る。

python3 tools/quiz_build.py     （何度実行しても同じ選手データなら同じ結果）

難易度
  1 初級: 五輪代表と総得点上位の選手の所属・ポジション、五輪出場選手当て
  2 中級: 得点のあるレギュラー選手の所属・ポジション、外国籍選手の国籍
  3 上級: 控え選手の所属、出身高校、背番号、チーム内の身長比べ
1問の形: {"c": men|women, "d": 1-3, "q": 問題, "a": [正解, 誤答x3], "x": 解説, "u": リンク, "t": 種類}
"""
import html
import json
import os
import random
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POS = ['アウトサイドヒッター', 'ミドルブロッカー', 'オポジット', 'セッター', 'リベロ']
TOP_N = 15  # 初級に入れる総得点上位の人数（男女それぞれ）


def text(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def attr(a, k):
    m = re.search(r'\bdata-%s="([^"]*)"' % k, a)
    return m.group(1) if m else ''


def parse():
    with open(os.path.join(ROOT, 'players.html'), encoding='utf-8') as f:
        h = f.read()
    out = []
    for m in re.finditer(r'<article class="pc"([^>]*)>(.*?)</article>', h, re.S):
        a, body = m.group(1), m.group(2)
        u = re.search(r'href="(players/[mw]\d+\.html)"', body)
        nm = re.search(r'<h3>(.*?)</h3>', body)
        tm = re.search(r'<div class="team">(.*?)</div>', body)
        meta = re.search(r'<p class="meta">(.*?)</p>', body)
        if not (u and nm and tm and meta):
            continue
        num, pos, hgt, nat = None, '', 0, ''
        for part in text(meta.group(1)).split('・'):
            if re.fullmatch(r'#\d+', part):
                num = int(part[1:])
            elif part in POS:
                pos = part
            elif re.fullmatch(r'\d+cm', part):
                hgt = int(part[:-2])
            elif part.startswith('到達'):
                pass
            elif part:
                nat = part
        sch = ''
        sm = re.search(r'<p class="sch"><span>出身校</span>(.*?)(?:<small>.*?</small>)?</p>', body)
        if sm:
            sch = re.sub(r'\s*[(（][^()（）]*[)）]$', '', text(sm.group(1)))  # 都道府県の付け方がまちまちなので外す（答えが見分けられないように）
        nb = re.search(r'<span class="nb">[^<]*</span>([^<]*)', body)
        pt = attr(a, 'pt')
        name = re.sub(r'(?<=[^\x00-\x7f])[ 　]+(?=[^\x00-\x7f])', '', text(re.sub(r'<span class="?tag[^>]*>.*?</span>', '', nm.group(1))))  # 「内定」の札を外し、空白の有無で答えが分からないように
        out.append({'u': u.group(1), 'name': name, 'team': text(tm.group(1)), 'g': attr(a, 'g'),
                    't': attr(a, 't'), 'pos': pos, 'num': num, 'h': hgt, 'nat': nat, 'sch': sch,
                    'nb': text(nb.group(1)) if nb else '', 'n': attr(a, 'n') == '1', 'pt': int(pt) if pt.isdigit() else 0})
    return out


COMMON = {'工業', '商業', '学園', '学院', '実業', '附属', '中央', '女子', '大学', '高等', '第一', '第二', '学校', '農業', '総合'}


def same_school(a, b):
    """「愛工大名電」と「愛知工業大学名電」のような別表記の同じ学校を誤答にしないための大まかな判定"""
    ca, cb = (re.sub(r'(高等学校|高校)$', '', x) for x in (a, b))
    return ca in cb or cb in ca or (ca[-2:] == cb[-2:] and ca[-2:] not in COMMON)


def olympian(p):
    return not p['nat'] and '五輪' in p['nb'] and '予選' not in p['nb']


def build():
    ps = parse()
    qs = []

    def add(p, d, t, q, ans, wrong, x, u=None):
        wrong = [w for w in dict.fromkeys(wrong) if w != ans]
        if len(wrong) < 3:
            return
        qs.append({'c': p['g'], 'd': d, 'q': q, 'a': [ans] + wrong[:3], 'x': x, 'u': u or p['u'], 't': t})

    for g in ('men', 'women'):
        gp = [p for p in ps if p['g'] == g]
        teams = sorted({p['team'] for p in gp})
        top = {p['u'] for p in sorted(gp, key=lambda p: -p['pt'])[:TOP_N] if p['pt'] > 0}
        famous = [p for p in gp if p['u'] in top or olympian(p)]
        fu = {p['u'] for p in famous}
        regular = [p for p in gp if p['u'] not in fu and p['pt'] > 0]
        bench = [p for p in gp if p['u'] not in fu and p['pt'] == 0]
        nats = sorted({p['nat'] for p in gp if p['nat']})
        schools = sorted({p['sch'] for p in gp if re.search(r'[^\x00-\x7f]', p['sch']) and not p['nat']})

        def team_q(p, d):
            r = random.Random(p['u'] + 'team')
            add(p, d, 'team', '%s選手の所属チームは？' % p['name'], p['team'],
                r.sample([x for x in teams if x != p['team']], 3), '%s選手は%s所属。' % (p['name'], p['team']))

        def pos_q(p, d):
            if not p['pos']:
                return
            r = random.Random(p['u'] + 'pos')
            add(p, d, 'pos', '%s選手のポジションは？' % p['name'], p['pos'],
                r.sample([x for x in POS if x != p['pos']], 3), '%s選手のポジションは%s。' % (p['name'], p['pos']))

        for p in famous:
            team_q(p, 1)
            pos_q(p, 1)
        plain = [p for p in gp if not p['nat'] and not p['n'] and not p['nb'] and p['pt'] > 0]  # 代表歴の無い選手だけを誤答に
        for p in [p for p in famous if olympian(p)]:
            r = random.Random(p['u'] + 'oly')
            add(p, 1, 'oly', 'この中で、日本代表としてオリンピックに出場した選手は？', p['name'],
                [x['name'] for x in r.sample(plain, min(3, len(plain)))], '%s選手は日本代表として%sに出場。' % (p['name'], p['nb']))

        for p in regular:
            team_q(p, 2)
            pos_q(p, 2)
        for p in [p for p in gp if p['nat']]:
            r = random.Random(p['u'] + 'nat')
            add(p, 2, 'nat', '%s選手の国籍は？' % p['name'], p['nat'], r.sample([x for x in nats if x != p['nat']], min(3, len(nats) - 1)),
                '%s選手の国籍は%s(%s)。' % (p['name'], p['nat'], p['team']))

        for p in bench:
            team_q(p, 3)
        for p in gp:
            if p['sch'] in schools:
                r = random.Random(p['u'] + 'sch')
                add(p, 3, 'sch', '%s選手の出身高校は？' % p['name'], p['sch'], r.sample([x for x in schools if not same_school(x, p['sch'])], 3),
                    '%s選手は%s出身。' % (p['name'], p['sch']))
            if p['num'] is not None:
                r = random.Random(p['u'] + 'num')
                mates = sorted({x['num'] for x in gp if x['team'] == p['team'] and x['num'] is not None and x['num'] != p['num']})
                if len(mates) >= 3:
                    add(p, 3, 'num', '%s選手(%s)の背番号は？' % (p['name'], p['team']), '%d番' % p['num'],
                        ['%d番' % n for n in r.sample(mates, 3)], '%s選手の背番号は%d番。' % (p['name'], p['num']))
        for tm in teams:
            mem = sorted([p for p in gp if p['team'] == tm and p['h']], key=lambda p: p['u'])
            r = random.Random(tm + 'tall')
            for _ in range(3):  # 1チーム3問まで。身長がすべて違う4人を選ぶ
                for _try in range(20):
                    four = r.sample(mem, 4) if len(mem) >= 4 else []
                    if four and len({p['h'] for p in four}) == 4:
                        break
                    four = []
                if not four:
                    break
                four.sort(key=lambda p: -p['h'])
                best = four[0]
                q = '%sのこの4人の中で、一番身長が高いのは？' % tm
                if any(x['q'] == q and x['a'][0] == best['name'] for x in qs):
                    continue
                add(best, 3, 'tall', q, best['name'], [p['name'] for p in four[1:]],
                    '、'.join('%s %dcm' % (p['name'], p['h']) for p in four) + '。')
    with open(os.path.join(ROOT, 'quiz.json'), 'w', encoding='utf-8') as f:
        json.dump(qs, f, ensure_ascii=False, separators=(',', ':'))
        f.write('\n')
    return qs


if __name__ == '__main__':
    qs = build()
    from collections import Counter
    c = Counter((q['c'], q['d']) for q in qs)
    print('quiz: %d questions' % len(qs), ' '.join('%s%d=%d' % (g, d, n) for (g, d), n in sorted(c.items())))
