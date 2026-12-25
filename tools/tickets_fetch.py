"""チケットV（ticket-v.jp、SV.LEAGUE公式チケット販売サイト）から、全26クラブのホームゲームとチケットの販売期間を取得して
tickets/data.json に保存する。

  python3 tools/tickets_fetch.py

- チームページ（ticket-v.jp/teams/?id=<チケットVのチームID>）から残りのホームゲーム（試合ID・日時・相手・会場）を読む。
  試合IDは www.svleague.jp の試合IDと同じ。
- 試合ページ（ticket-v.jp/ticket/?id=<試合ID>）から販売の枠（「ファンクラブ限定販売」「一般発売」などのラベル・名前・販売期間・状態）を読む。
  チケットVに販売情報がまだ出ていない試合は windows が空になる（その場合は tools/tickets_manual.json のクラブ発表の日程を使う）。
- 終わった販売枠はチケットVのページから消えるため、前回の tickets/data.json にあった分を残す（keep_ended）。
- 一度取った試合ページは FRESH（45日より先の試合は FRESH_FAR）以内なら取り直さない（全試合を毎回取ると約5分かかるため）。
"""
import datetime
import html
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'tickets', 'data.json')
B = 'https://ticket-v.jp'
FRESH = datetime.timedelta(hours=20)       # 45日以内の試合はこれより古ければ取り直す
FRESH_FAR = datetime.timedelta(hours=70)   # それより先の試合
# このサイトのチームコード → チケットVのチームID
TV = {'ara': 457, 'den': 265, 'ast': 264, 'gun': 458, 'age': 281, 'nec': 284, 'kur': 277,
      'pfu': 275, 'aai': 266, 'tsh': 283, 'omv': 285, 'him': 481, 'oka': 263, 'hsm': 261,
      'vor': 479, 'hys': 483, 'tgb': 495, 'mtd': 461, 'tos': 257, 'stg': 268, 'wdn': 258,
      'osb': 256, 'sun': 252, 'skb': 251, 'hth': 255, 'kag': 499}


def now_jst():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)


def get(url):
    for i in range(3):
        r = subprocess.run(['curl', '-sL', '--max-time', '40', url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout.decode('utf-8', 'replace')
        time.sleep(2)
    raise RuntimeError('fetch failed: ' + url)


def txt(x):
    return unicodedata.normalize('NFKC', re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip())


def team_games(code):
    """チームページの「HOME」タブのホームゲーム一覧 [{id, date, time, away, venue}]"""
    s = get('%s/teams/?id=%d' % (B, TV[code]))
    a, b = s.find('id="home-matches"'), s.find('id="all-matches"')
    if a < 0:
        raise RuntimeError('home list not found')
    s = s[a:b if b > a else len(s)]
    out = []
    for blk in re.split(r'<div class="list__box', s)[1:]:
        m = re.search(r'ticket/\?id=(\d+)', blk)
        y = re.search(r'class="year[^"]*">\s*(\d{4})', blk)
        md = re.search(r'class="date[^"]*">\s*(\d+)\.(\d+)', blk)
        if not (m and y and md):
            continue
        tm = re.search(r'class="time[^"]*">\s*(\d+:\d+)', blk)
        nm = re.findall(r'class="name">(.*?)</div>', blk, re.S)
        vn = re.search(r'class="body__venue">(.*?)</div>', blk, re.S)
        out.append({'id': m.group(1), 'date': '%s-%02d-%02d' % (y.group(1), int(md.group(1)), int(md.group(2))),
                    'time': tm.group(1) if tm else '', 'away': txt(nm[1]) if len(nm) > 1 else '',
                    'venue': txt(vn.group(1)).split('|')[0].strip() if vn else ''})
    return out


def windows(gid):
    """試合ページの販売枠 [{kind, title, start, end, state}]。start/end は 'YYYY-MM-DDTHH:MM'"""
    s = get('%s/ticket/?id=%s' % (B, gid))
    out = []
    for blk in re.split(r'<div class="list__box', s)[1:]:
        lb = re.search(r'class="box__label">(.*?)</div>', blk, re.S)
        ti = re.search(r'class="box__title">(.*?)</h2>', blk, re.S)
        tm = re.search(r'class="box__time">(.*?)</div>', blk, re.S)
        bt = re.search(r'class="box__button">(.*?)</div>', blk, re.S)
        ds = re.findall(r'(\d{4})/(\d{2})/(\d{2})\([A-Za-z]+\)\s*(\d{2}:\d{2})', tm.group(1) if tm else '')
        if not ds:
            continue
        iso = ['%s-%s-%sT%s' % d for d in ds]
        state = txt(bt.group(1)) if bt else ''
        state = '終了' if re.search(r'終了|完売|売切', state) else ('購入' if '購入する' in state else state[:20])
        out.append({'kind': txt(lb.group(1)) if lb else '', 'title': txt(ti.group(1)) if ti else '',
                    'start': iso[0], 'end': iso[1] if len(iso) > 1 else '', 'state': state})
    return out


def keep_ended(new, prev, now):
    """チケットVは終わった販売枠（ファンクラブ一次先行など）をページから消すので、前回の記録にあった終了済みの枠を残す。
    消えたままにすると「FC先行」の最初の開始日が後ろにずれる。同じ種別・名前の枠が今もあれば（日時の訂正を含む）今のページを優先する。"""
    if not new:
        return new
    names = {(w['kind'], w['title']) for w in new}
    t = now.strftime('%Y-%m-%dT%H:%M')
    ended = [dict(w, state='終了') for w in prev if w.get('end') and w['end'] <= t and (w['kind'], w['title']) not in names]
    return sorted(ended + new, key=lambda w: w['start']) if ended else new


def main():
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding='utf-8'))
        except Exception:
            old = {}
    og = old.get('games', {})
    now = now_jst()
    today = now.date().isoformat()
    teams, games, fetched, failed = {}, {}, 0, 0
    for code in TV:
        try:
            lst = team_games(code)
        except Exception as e:
            print('tickets: team skip', code, e)
            failed += 1
            lst = [dict(v, id=k) for k, v in og.items() if v.get('home') == code]
        teams[code] = [x['id'] for x in lst]
        for x in lst:
            if x['date'] < today:
                continue
            prev = og.get(x['id'], {})
            g = dict(x, home=code)
            g.pop('id')
            try:
                at = datetime.datetime.fromisoformat(prev.get('fetched', '2000-01-01T00:00'))
            except ValueError:
                at = datetime.datetime(2000, 1, 1)
            far = x['date'] > (now.date() + datetime.timedelta(days=45)).isoformat()
            if prev and prev.get('home') == code and now - at < (FRESH_FAR if far else FRESH):
                g['windows'], g['fetched'] = prev.get('windows', []), prev['fetched']
            else:
                try:
                    # 日程が変わった試合は販売も組み直されるので、前の枠は引き継がない
                    past = prev.get('windows', []) if prev.get('date') == x['date'] else []
                    g['windows'] = keep_ended(windows(x['id']), past, now)
                    g['fetched'] = now.strftime('%Y-%m-%dT%H:%M')
                    fetched += 1
                    time.sleep(0.3)
                except Exception as e:
                    print('tickets: game skip', x['id'], e)
                    failed += 1
                    g['windows'], g['fetched'] = prev.get('windows', []), prev.get('fetched', '')
            games[x['id']] = g
        time.sleep(0.3)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump({'updated': now.strftime('%Y-%m-%dT%H:%M'), 'teams': teams, 'games': games}, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write('\n')
    on = sum(1 for g in games.values() if g['windows'])
    print('tickets fetch: %d games (%d with sale info), fetched %d, failed %d' % (len(games), on, fetched, failed))
    return failed


if __name__ == '__main__':
    sys.exit(1 if main() and '--strict' in sys.argv else 0)
