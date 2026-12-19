/* チャンピオンシップ進出確率（目安）: 残りの試合を1万回シミュレーションして数える。
   - チームの強さ = 今季のセット取得率（sim/standings.json の sw / sl、少ない試合数のぶれを抑えるため10-10を足す）
   - 各セットの勝率 = 2チームの強さの差（ロジット）から出し、5セットマッチを1セットずつ回す
   - 日程がわかっている試合（predict/games.json の未消化分）は実際の相手、まだ出ていない分はリーグ内のランダムな相手
   - 並び順はサイトの順位表と同じ(勝利数 → 勝点 → セット率)。CS進出は男子が上位6、女子が各地区上位3＋残り8チームの上位2（計8）
   乱数は固定シードなので、データが同じなら何度開いても同じ数字になる。 */
(function () {
  var TOTAL = {men: 44, women: 38};  // レギュラーシーズンの1チームあたり試合数
  var N = 10000;
  var box = document.getElementById('odds');
  if (!box) return;
  var g = 'men', base = null, all = [];
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function rng(seed) { return function () { seed |= 0; seed = seed + 0x6D2B79F5 | 0; var t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function logit(p) { return Math.log(p / (1 - p)); }

  function run() {
    var rows = base[g], idx = {}, n = rows.length;
    rows.forEach(function (r, i) { idx[r.code] = i; });
    var L = rows.map(function (r) { return logit((r.sw + 10) / (r.sw + r.sl + 20)); });
    var done = {};
    (base.done || []).forEach(function (id) { done[id] = 1; });
    var known = all.filter(function (x) { return x.g === g && !x.res && x.hs === '' && !done[x.id] && idx[x.h] != null && idx[x.a] != null; });
    var left = rows.map(function (r) { return Math.max(0, TOTAL[g] - r.gp); });
    known.forEach(function (x) { left[idx[x.h]]--; left[idx[x.a]]--; });
    var R = rng(20261219), top = new Array(n).fill(0), first = new Array(n).fill(0), wsum = new Array(n).fill(0);
    var W = new Array(n), P = new Array(n), SW = new Array(n), SL = new Array(n);
    function play(i, j, both) {
      var q = 1 / (1 + Math.exp(L[j] - L[i])), a = 0, b = 0;
      while (a < 3 && b < 3) { if (R() < q) a++; else b++; }
      SW[i] += a; SL[i] += b;
      if (a > b) { W[i]++; P[i] += b === 2 ? 2 : 3; } else if (a === 2) P[i] += 1;
      if (both) {
        SW[j] += b; SL[j] += a;
        if (b > a) { W[j]++; P[j] += a === 2 ? 2 : 3; } else if (b === 2) P[j] += 1;
      }
    }
    for (var s = 0; s < N; s++) {
      for (var i = 0; i < n; i++) { W[i] = rows[i].w; P[i] = rows[i].pt; SW[i] = rows[i].sw; SL[i] = rows[i].sl; }
      for (var k = 0; k < known.length; k++) play(idx[known[k].h], idx[known[k].a], true);
      for (i = 0; i < n; i++) {
        for (var m = 0; m < left[i]; m++) {
          var j = Math.floor(R() * (n - 1)); if (j >= i) j++;
          play(i, j, false);
        }
      }
      var groups = {}, rest = [];
      var cmp = function (x, y) { return (W[y] - W[x]) || (P[y] - P[x]) || (SW[y] / Math.max(SL[y], 1) - SW[x] / Math.max(SL[x], 1)); };
      for (i = 0; i < n; i++) { var c = rows[i].conf || ''; (groups[c] = groups[c] || []).push(i); wsum[i] += W[i]; }
      Object.keys(groups).forEach(function (c) {
        var o = groups[c].sort(cmp);
        first[o[0]]++;
        if (g === 'men') for (var t = 0; t < 6 && t < o.length; t++) top[o[t]]++;
        else { for (t = 0; t < o.length; t++) { if (t < 3) top[o[t]]++; else rest.push(o[t]); } }
      });
      if (g === 'women') { rest.sort(cmp); for (var u = 0; u < 2 && u < rest.length; u++) top[rest[u]]++; }  // 各地区上位3 + 残りの上位2
    }
    // 勝利数だけで決まる「確定」「消滅」（勝利数が並んだら届かない側に数えるので、確定は控えめに出る）
    var mx = rows.map(function (r) { return r.w + Math.max(0, TOTAL[g] - r.gp); });
    function lock(i) {
      var r = rows[i], conf = [], all = [];
      rows.forEach(function (o, j) { if (j !== i) { all.push(j); if (o.conf === r.conf) conf.push(j); } });
      var cnt = function (list, f) { return list.filter(f).length; };
      if (g === 'men') {
        if (cnt(all, function (j) { return mx[j] >= r.w; }) < 6) return 'in';
        if (cnt(all, function (j) { return rows[j].w > mx[i]; }) >= 6) return 'out';
      } else {
        if (cnt(conf, function (j) { return mx[j] >= r.w; }) < 3) return 'in';
        if (cnt(conf, function (j) { return rows[j].w > mx[i]; }) >= 3 && cnt(all, function (j) { return rows[j].w > mx[i]; }) >= 8) return 'out';
      }
      return '';
    }
    return rows.map(function (r, i) {
      return {r: r, top: top[i] / N, first: first[i] / N, w: wsum[i] / N, sr: (r.sw + 10) / (r.sw + r.sl + 20), lock: lock(i)};
    });
  }
  function pct(p) { return p >= 0.995 ? '99%+' : p > 0 && p < 0.005 ? '1%未満' : Math.round(p * 100) + '%'; }

  function render() {
    var res = run(), html = '', groups = {}, keys = [];
    res.sort(function (a, b) { return (b.top - a.top) || (b.first - a.first) || (b.w - a.w); });
    res.forEach(function (x) { var c = x.r.conf || ''; if (!groups[c]) { groups[c] = []; keys.push(c); } groups[c].push(x); });
    keys.forEach(function (c) {
      if (c) html += '<h3>' + esc(c) + '</h3>';
      html += '<div class="scroll"><table class="tbl"><tr><th>チーム</th><th class="n">勝-敗</th>' +
        '<th class="n">CS進出</th><th class="n">' + (g === 'men' ? '1位' : '地区1位') + '</th>' +
        '<th class="n hide">予想勝利数</th></tr>';
      groups[c].forEach(function (x) {
        var bar = x.top;
        html += '<tr><td class="tm"><a href="teams/' + esc(x.r.code) + '.html">' + esc(x.r.name) + '</a></td><td class="n">' + x.r.w + '勝' + x.r.l + '敗</td>' +
          '<td class="n v"><b>' + (x.lock === 'in' ? 'CS確定' : x.lock === 'out' ? '消滅' : pct(bar)) + '</b><div class="wl"><i style="width:' + (bar * 100).toFixed(1) + '%"></i></div></td>' +
          '<td class="n">' + pct(x.first) + '</td>' +
          '<td class="n hide">' + x.w.toFixed(1) + '</td></tr>';
      });
      html += '</table></div>';
    });
    document.getElementById('odds-table').innerHTML = html;
    document.getElementById('odds-note').textContent = (g === 'men' ? '上位6チームに入る確率(CS進出)と1位になる確率。' : 'CS進出(各地区上位3＋残り8チームのうち上位2)の確率と、地区1位になる確率。') +
      '1チーム' + TOTAL[g] + '試合として、残りの試合を' + N.toLocaleString() + '回シミュレーションした目安です。「CS確定」「消滅」は残り試合の勝敗に関係なく決まったチーム。';
  }

  document.addEventListener('click', function (e) {
    var s = e.target.closest('.seg button[data-g]');
    if (s && base) { g = s.getAttribute('data-g'); render(); }
  });
  Promise.all([fetch('sim/standings.json').then(function (r) { return r.json(); }), fetch('predict/games.json').then(function (r) { return r.json(); })])
    .then(function (v) { base = v[0]; all = v[1].games || []; render(); })
    .catch(function () { document.getElementById('odds-note').textContent = '読み込めませんでした。時間をおいて開き直してください。'; });
})();
