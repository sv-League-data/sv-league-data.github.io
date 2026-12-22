/* 選手比較: 選手名鑑(players.html)から選手一覧を、選手ページ(players/<id>.html)からプロフィールとスタッツを読み、2人を並べる。
   ?a=<選手ID>&b=<選手ID> で比較を共有できる。データは毎日の更新で書き換わる各ページをそのまま読むので、別の保守は不要。 */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var list = [], byLabel = {}, byId = {}, cache = {};
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function doc(url) { return fetch(url).then(function (r) { if (!r.ok) throw r.status; return r.text(); }).then(function (t) { return new DOMParser().parseFromString(t, 'text/html'); }); }
  function txt(el) { return el ? el.textContent.trim() : ''; }

  function player(id) {
    if (cache[id]) return cache[id];
    cache[id] = doc('players/' + id + '.html').then(function (d) {
      var h1 = d.querySelector('main h1');
      if (h1) h1.querySelectorAll('.tag').forEach(function (t) { t.remove(); });
      var prof = {};
      d.querySelectorAll('.stat-row > div').forEach(function (x) { prof[txt(x.querySelector('small'))] = txt(x.querySelector('b')); });
      var stats = {}, order = [];
      d.querySelectorAll('.bar').forEach(function (b) {
        var k = txt(b.querySelector('.who b'));
        if (!k) return;
        var v = b.querySelector('.val'), c = v && v.querySelector('.cnt'), cnt = txt(c);
        if (c) c.remove();
        order.push(k);
        stats[k] = {pos: parseInt(txt(b.querySelector('.pos')), 10), val: txt(v), cnt: cnt, sub: txt(b.querySelector('.who small'))};
      });
      return {id: id, name: txt(h1), team: (byId[id] || {}).team || '', prof: prof, stats: stats, order: order};
    });
    return cache[id];
  }

  function cell(v, win) { return '<td class="n' + (win ? ' win' : '') + '">' + v + '</td>'; }

  function render() {
    var a = byLabel[$('cp-a').value], b = byLabel[$('cp-b').value];
    var ids = [a && a.id, b && b.id];
    var q = new URLSearchParams();
    if (ids[0]) q.set('a', ids[0]);
    if (ids[1]) q.set('b', ids[1]);
    history.replaceState(null, '', q.toString() ? '?' + q : location.pathname);
    if (!ids[0] || !ids[1]) { $('cp-note').textContent = '2人とも選ぶと比較が出ます。'; $('cp-out').innerHTML = ''; $('cp-share').hidden = true; return; }
    $('cp-note').textContent = '読み込み中…';
    Promise.all([player(ids[0]), player(ids[1])]).then(function (v) {
      var A = v[0], B = v[1];
      var h = '<div class="scroll"><table class="tbl cp"><tr><th>項目</th><th class="n">' + esc(A.name) + '</th><th class="n">' + esc(B.name) + '</th></tr>';
      h += '<tr><td>選手ページ</td>' + cell('<a href="players/' + A.id + '.html">' + esc(A.name) + '</a>') + cell('<a href="players/' + B.id + '.html">' + esc(B.name) + '</a>') + '</tr>';
      h += '<tr><td>チーム</td>' + cell(esc(A.team)) + cell(esc(B.team)) + '</tr>';
      ['背番号', 'ポジション', '身長', '最高到達点', '国籍'].forEach(function (k) {
        if (!A.prof[k] && !B.prof[k]) return;
        var an = parseInt(A.prof[k], 10), bn = parseInt(B.prof[k], 10), hi = /身長|到達/.test(k) && an && bn && an !== bn;
        h += '<tr><td>' + k + '</td>' + cell(esc(A.prof[k] || '-'), hi && an > bn) + cell(esc(B.prof[k] || '-'), hi && bn > an) + '</tr>';
      });
      h += '</table></div><h3>スタッツ(公式記録の個人ランキング)</h3><p class="lead">数字は記録、小さい字は男女別の順位。順位が上の方に色。順位がつかない項目は「-」。</p>';
      h += '<div class="scroll"><table class="tbl cp"><tr><th>項目</th><th class="n">' + esc(A.name) + '</th><th class="n">' + esc(B.name) + '</th></tr>';
      var keys = A.order.slice();
      B.order.forEach(function (k) { if (keys.indexOf(k) < 0) keys.push(k); });
      var winsA = 0, winsB = 0;
      keys.forEach(function (k) {
        var x = A.stats[k], y = B.stats[k];
        var xa = x && x.pos, yb = y && y.pos;
        // 失点・失敗のように少ない方が良い項目は、順位の意味が逆になりうるので色をつけない
        var neutral = /失点|失敗|ミス/.test(k);
        var aw = !neutral && xa && (!yb || xa < yb), bw = !neutral && yb && (!xa || yb < xa);
        if (aw) winsA++;
        if (bw) winsB++;
        var f = function (s) { return s ? '<b>' + esc(s.val) + '</b>' + (s.cnt ? '<small>' + esc(s.cnt) + '</small>' : '') + '<small>' + s.pos + '位</small>' : '-'; };
        h += '<tr><td>' + esc(k) + '</td>' + cell(f(x), aw) + cell(f(y), bw) + '</tr>';
      });
      h += '</table></div>';
      $('cp-out').innerHTML = h;
      $('cp-note').textContent = keys.length ? '順位で上回った項目: ' + A.name + ' ' + winsA + ' / ' + B.name + ' ' + winsB + '(全' + keys.length + '項目)' : 'どちらもまだスタッツの順位がありません。';
      var text = A.name + '(' + A.team + ') vs ' + B.name + '(' + B.team + ')\nスタッツを比べてみた\n#SVリーグ #バレーボール\n';
      $('cp-share').href = 'https://x.com/intent/post?text=' + encodeURIComponent(text) + '&url=' + encodeURIComponent('https://svdataleague.com/compare.html?a=' + A.id + '&b=' + B.id);
      $('cp-share').hidden = false;
    }).catch(function () { $('cp-note').textContent = '選手ページを読み込めませんでした。'; });
  }

  doc('players.html').then(function (d) {
    var opts = '';
    d.querySelectorAll('article.pc').forEach(function (art) {
      var a = art.querySelector('a.pcl'), m = a && a.getAttribute('href').match(/players\/(\w+)\.html/);
      if (!m) return;
      var p = {id: m[1], name: txt(a.querySelector('h3')), team: txt(a.querySelector('.team'))};
      p.label = p.name + '(' + p.team + ')';
      list.push(p); byLabel[p.label] = p; byId[p.id] = p;
      opts += '<option value="' + esc(p.label) + '">';
    });
    $('cp-list').innerHTML = opts;
    var q = new URLSearchParams(location.search);
    if (byId[q.get('a')]) $('cp-a').value = byId[q.get('a')].label;
    if (byId[q.get('b')]) $('cp-b').value = byId[q.get('b')].label;
    render();
  }).catch(function () { $('cp-note').textContent = '選手一覧を読み込めませんでした。'; });
  ['cp-a', 'cp-b'].forEach(function (id) { $(id).addEventListener('change', render); });
  $('cp-form').addEventListener('submit', function (e) { e.preventDefault(); render(); });
})();
