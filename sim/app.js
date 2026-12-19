/* 順位シミュレーター: 現在の順位(sim/standings.json)に、選んだ試合結果を足して順位を出し直す。
   並び順はサイトの順位表と同じ(勝利数 → 勝点 → セット率)。選んだ結果はこの端末にだけ保存する。 */
(function () {
  var SCORES = [[3, 0], [3, 1], [3, 2], [2, 3], [1, 3], [0, 3]];
  var KEY = 'sv-sim-v1';
  var g = 'men', base = null, games = [], picks = {};
  try { picks = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { picks = {}; }
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(picks)); } catch (e) {} }

  function order(rows) {
    return rows.slice().sort(function (a, b) {
      return (b.w - a.w) || (b.pt - a.pt) || ((b.sw / Math.max(b.sl, 1)) - (a.sw / Math.max(a.sl, 1)));
    });
  }
  function groups(rows) {
    var out = {}, keys = [];
    rows.forEach(function (r) { var k = r.conf || ''; if (!out[k]) { out[k] = []; keys.push(k); } out[k].push(r); });
    return keys.map(function (k) { return [k, out[k]]; });
  }
  function simulate() {
    var t = {};
    base[g].forEach(function (r) { t[r.code] = {code: r.code, name: r.name, full: r.full, conf: r.conf, gp: r.gp, w: r.w, l: r.l, pt: r.pt, sw: r.sw, sl: r.sl}; });
    games.forEach(function (x) {
      var p = picks[x.id]; if (p == null || !t[x.h] || !t[x.a]) return;
      var s = SCORES[p], H = t[x.h], A = t[x.a], hw = s[0] > s[1];
      H.gp++; A.gp++; H.sw += s[0]; H.sl += s[1]; A.sw += s[1]; A.sl += s[0];
      var W = hw ? H : A, L = hw ? A : H;
      W.w++; L.l++;
      if (Math.min(s[0], s[1]) === 2) { W.pt += 2; L.pt += 1; } else { W.pt += 3; }
    });
    return Object.keys(t).map(function (k) { return t[k]; });
  }

  function renderTable() {
    var now = simulate(), before = {};
    groups(order(base[g])).forEach(function (gr) { gr[1].forEach(function (r, i) { before[r.code] = i + 1; }); });
    var html = '';
    groups(order(now)).forEach(function (gr) {
      if (gr[0]) html += '<h3>' + esc(gr[0]) + '</h3>';
      html += '<div class="scroll"><table class="tbl"><tr><th>#</th><th>チーム</th><th class="n">勝</th><th class="n">敗</th><th class="n">Pt</th><th class="n hide">セット率</th></tr>';
      gr[1].forEach(function (r, i) {
        var mv = before[r.code] - (i + 1);
        var m = mv > 0 ? '<span class="sm-mv up">↑' + mv + '</span>' : mv < 0 ? '<span class="sm-mv dn">↓' + (-mv) + '</span>' : '';
        var cs = (g === 'men' && i < 6) ? ' class="cs"' : '';
        html += '<tr' + cs + '><td><span class="rk">' + (i + 1) + '</span></td><td class="tm"><a href="teams/' + esc(r.code) + '.html">' + esc(r.full) + '</a>' + m +
          '</td><td class="n">' + r.w + '</td><td class="n">' + r.l + '</td><td class="n"><b>' + r.pt + '</b></td><td class="n hide">' + (r.sw / Math.max(r.sl, 1)).toFixed(3) + '</td></tr>';
      });
      html += '</table></div>';
    });
    $('sm-table').innerHTML = html;
    var n = games.filter(function (x) { return picks[x.id] != null; }).length;
    $('sm-note').textContent = (g === 'men' ? '上位6チーム(色付き)がチャンピオンシップへ。' : '東西の地区ごとの順位。') +
      '結果を選んだ試合: ' + n + ' / ' + games.length + '。並び順は勝利数 → 勝点 → セット率。';
    var top = order(now).slice(0, 3).map(function (r, i) { return (i + 1) + '位 ' + r.name; }).join(' / ');
    if (g === 'women') top = groups(order(now)).map(function (gr) { return gr[0] + '1位 ' + gr[1][0].name; }).join(' / ');
    var text = 'SVリーグ' + (g === 'men' ? '男子' : '女子') + 'の順位をシミュレーションしたら…\n' + top + '\n#SVリーグ #バレーボール\n';
    $('sm-share').href = 'https://x.com/intent/post?text=' + encodeURIComponent(text) + '&url=' + encodeURIComponent('https://svdataleague.com/sim.html');
  }

  function renderGames() {
    if (!games.length) { $('sm-games').innerHTML = '<p class="mute">今わかっている今後の試合はありません。</p>'; return; }
    var html = '', day = '';
    games.forEach(function (x) {
      if (x.date !== day) {
        day = x.date; var ymd = day.split('-').map(Number), d = new Date(Date.UTC(ymd[0], ymd[1] - 1, ymd[2]));
        html += '<h3 class="day">' + ymd[1] + '月' + ymd[2] + '日(' + '日月火水木金土'[d.getUTCDay()] + ')</h3>';
      }
      html += '<div class="sm-game"><p class="vs"><span>' + esc(x.hn) + '</span><small>' + esc(x.time || '') + '</small><span>' + esc(x.an) + '</span></p><div class="sm-pick" role="group" aria-label="' + esc(x.hn + ' 対 ' + x.an) + 'の結果">';
      SCORES.forEach(function (s, i) {
        html += '<button type="button" data-id="' + esc(x.id) + '" data-i="' + i + '" aria-pressed="' + (picks[x.id] === i) + '">' + s[0] + '-' + s[1] + '</button>';
      });
      html += '</div></div>';
    });
    $('sm-games').innerHTML = html;
  }

  function load() {
    var done = {};
    (base.done || []).forEach(function (id) { done[id] = 1; });
    games = (window.__smAll || []).filter(function (x) { return x.g === g && !x.res && x.hs === '' && !done[x.id]; })
      .sort(function (a, b) { return a.start < b.start ? -1 : a.start > b.start ? 1 : 0; });
    renderGames(); renderTable();
  }

  document.addEventListener('click', function (e) {
    var b = e.target.closest('.sm-pick button');
    if (b) {
      var id = b.getAttribute('data-id'), i = +b.getAttribute('data-i');
      if (picks[id] === i) delete picks[id]; else picks[id] = i;
      save();
      b.parentNode.querySelectorAll('button').forEach(function (o) { o.setAttribute('aria-pressed', String(picks[id] === +o.getAttribute('data-i'))); });
      renderTable();
      return;
    }
    var s = e.target.closest('.seg button[data-g]');
    if (s) {
      g = s.getAttribute('data-g');
      document.querySelectorAll('.seg button[data-g]').forEach(function (o) { o.setAttribute('aria-pressed', String(o === s)); });
      load();
    }
  });
  $('sm-random').addEventListener('click', function () {
    games.forEach(function (x) { if (picks[x.id] == null) picks[x.id] = Math.floor(Math.random() * 6); });
    save(); renderGames(); renderTable();
  });
  $('sm-reset').addEventListener('click', function () {
    games.forEach(function (x) { delete picks[x.id]; });
    save(); renderGames(); renderTable();
  });

  Promise.all([fetch('sim/standings.json').then(function (r) { return r.json(); }), fetch('predict/games.json').then(function (r) { return r.json(); })])
    .then(function (v) { base = v[0]; window.__smAll = v[1].games || []; load(); })
    .catch(function () { $('sm-note').textContent = '読み込めませんでした。時間をおいて開き直してください。'; });
})();
