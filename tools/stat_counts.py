"""個人スタッツの率の下に出す「成功/本数」の表記。player_ranks.py と update.py（自動更新）から使う。
公式の個人ランキングの行（順位・氏名・チーム名・値・試合数・セット数・…）から文字を作る。
- アタック決定率: 決定本数/打数
- サーブ効果率・サーブレシーブ成功率は単純な 成功÷本数 ではないので、計算に使う内訳を並べる
"""
ATTACK = ('1', '13', '2')  # 決定率・フロント・バック
SERVE = '7'
RECEIVE = '8'
FORMULA = {
    SERVE: 'サーブ効果率=(エース×100+効果×25−失点×25)÷打数。',
    RECEIVE: 'サーブレシーブ成功率=(優×100+良×50)÷受数。',
}


def text(cid, cells):
    """cells: 公式ランキングの1行（全列）。率でない項目や列が足りない行は空文字"""
    cid, v = str(cid), cells[6:]
    need = 3 if cid in ATTACK else 4 if cid in (SERVE, RECEIVE) else 0
    if not need or len(v) < need or not all(x.isdigit() for x in v[:need]):
        return ''
    if cid in ATTACK:
        return '%s/%s本' % (v[1], v[0])
    if cid == SERVE:
        return '%s本中 エース%s・効果%s・失点%s' % (v[0], v[1], v[2], v[3])
    return '%s本中 優%s・良%s' % (v[0], v[1], v[2])


def small(cid, cells):
    """表示用のHTML。「本中」と・の後ろでだけ折り返す"""
    t = text(cid, cells)
    return '<small class="cnt">%s</small>' % t.replace('・', '・<wbr>') if t else ''
