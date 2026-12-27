/* アクセス解析（Googleアナリティクス4）と広告（Googleアドセンス）の設定。
   IDが空のあいだは何も読み込まず、広告枠も表示しない。
   - GA_ID:          GA4の測定ID（例: G-XXXXXXXXXX）
   - ADSENSE_CLIENT: アドセンスのサイト運営者ID（例: ca-pub-1234567890123456）
   - ADSENSE_SLOT:   広告ユニットのID（数字。ディスプレイ広告・レスポンシブで作成）
   - AD_MID:         本文の途中に足す広告の数（0〜2）。ページ下の1枠と合わせて最大3枠。
                     見づらいときは 0 にすれば、ページ下の1枠だけに戻る。
                     本文の区切り（section の間）にだけ入れ、広告どうしの間には必ず1つ以上の section を挟む。
   - X_ACCOUNT:      サイトのXアカウント（@なし。例: svdataleague）。書くと全ページに「Xでフォロー」が出る。
                     空のあいだはシェアボタン（X・LINE）だけを出す。 */
(function () {
  var SITE = {
    GA_ID: 'G-CFSDFNSC7S',
    ADSENSE_CLIENT: 'ca-pub-6685902407461823',
    ADSENSE_SLOT: '6555444562',
    AD_MID: 2,
    X_ACCOUNT: 'SVfandata'
  };

  // ページ下（広告枠の上）に「このページをシェア」と「Xでフォロー」を出す。about / contact / privacy は出さない
  function addShare() {
    var main = document.querySelector('main');
    if (!main || /\/(about|contact|privacy)(\.html)?$/.test(location.pathname)) return;
    var c = document.querySelector('link[rel="canonical"]');
    var url = c ? c.href : location.href.split('#')[0];
    var title = document.title.replace(/\s*\|\s*SVリーグ ファンデータ$/, '');
    var tag = '#SVリーグ #バレーボール';
    var box = document.createElement('aside');
    box.className = 'share';
    box.setAttribute('aria-label', 'シェア');
    var h = '<div class="wrap"><div class="watch"><p>このページをシェア</p><span class="share-btns">' +
      '<a class="btn" href="https://x.com/intent/post?text=' + encodeURIComponent(title + '\n' + tag + '\n') + '&url=' + encodeURIComponent(url) + '" rel="noopener" target="_blank">Xでシェア</a> ' +
      '<a class="btn" href="https://social-plugins.line.me/lineit/share?url=' + encodeURIComponent(url) + '" rel="noopener" target="_blank">LINEで送る</a>';
    if (SITE.X_ACCOUNT) {
      h += ' <a class="btn o" href="https://x.com/' + encodeURIComponent(SITE.X_ACCOUNT) + '" rel="noopener" target="_blank">Xでフォロー</a>';
    }
    box.innerHTML = h + '</span></div></div>';
    var ad = main.querySelector(':scope > aside.ad');
    if (ad) main.insertBefore(box, ad); else main.appendChild(box);
  }
  // フッターに「公式X」リンク（全ページ）
  function addFooterX() {
    if (SITE.X_ACCOUNT) {
      var f = document.querySelector('footer .wrap p:last-child');
      if (f) {
        f.appendChild(document.createTextNode(' ・ '));
        var a = document.createElement('a');
        a.href = 'https://x.com/' + encodeURIComponent(SITE.X_ACCOUNT);
        a.rel = 'noopener';
        a.textContent = '公式X';
        f.appendChild(a);
      }
    }
  }
  // フッターに「データの見方」リンク（全ページ。guide.html 自身は除く）
  function addFooterGuide() {
    var f = document.querySelector('footer .wrap p:last-child');
    if (!f || /\/guide(\.html)?$/.test(location.pathname)) return;
    var first = f.querySelector('a');
    var a = document.createElement('a');
    a.href = '/guide.html';
    a.textContent = 'データの見方・計算方法';
    var ref = first ? first.nextSibling : null;  // 「このサイトについて」の直後に入れる
    f.insertBefore(document.createTextNode(' ・ '), ref);
    f.insertBefore(a, ref);
  }
  addShare();
  addFooterGuide();
  addFooterX();

  // 推しチーム：チームページで登録（端末の localStorage にだけ保存）すると、トップに次の試合と最新の結果を出す
  function addOshi() {
    var KEY = 'svd_oshi', path = location.pathname, oshi = '';
    try { oshi = localStorage.getItem(KEY) || ''; } catch (e) { return; }
    var m = path.match(/\/teams\/([a-z0-9]+)(\.html)?$/);
    if (m) {
      var h1 = document.querySelector('main h1');
      if (!h1) return;
      var p = document.createElement('p');
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn o';
      var label = function () { b.textContent = oshi === m[1] ? '★ 推しチームに登録中（押すと解除）' : '☆ 推しチームに登録'; };
      label();
      b.onclick = function () {
        oshi = oshi === m[1] ? '' : m[1];
        try { if (oshi) localStorage.setItem(KEY, oshi); else localStorage.removeItem(KEY); } catch (e) {}
        label();
      };
      p.appendChild(b);
      var s = document.createElement('small');
      s.className = 'mute';
      s.style.display = 'block';
      s.style.marginTop = '8px';
      s.textContent = '登録するとトップページにこのチームの次の試合と結果が出ます';
      p.appendChild(s);
      h1.parentNode.insertBefore(p, h1.nextSibling);
      return;
    }
    if (!/^\/(index\.html)?$/.test(path)) return;
    var hero = document.querySelector('main > section.hero') || document.querySelector('section.hero');
    if (!hero) return;
    var sec = document.createElement('section');
    sec.id = 'oshi';
    if (!oshi) {
      sec.innerHTML = '<div class="wrap"><p class="mute">チームページの「推しチームに登録」を押すと、ここに推しチームの次の試合と最新の結果が出ます。</p></div>';
      hero.parentNode.insertBefore(sec, hero.nextSibling);
      return;
    }
    fetch('/teams/' + encodeURIComponent(oshi) + '.html').then(function (r) { return r.ok ? r.text() : ''; }).then(function (t) {
      if (!t) return;
      var d = new DOMParser().parseFromString(t, 'text/html');
      var name = d.querySelector('main h1');
      var pick = function (title, show) {  // 見出しの後ろにある最初の日付と試合
        var h = [].filter.call(d.querySelectorAll('h2'), function (x) { return x.textContent.indexOf(title) === 0; })[0];
        if (!h) return '';
        var day = h.parentNode.querySelector('h3.day'), ul = h.parentNode.querySelector('ul.games');
        return day && ul ? '<h3>' + show + '</h3>' + day.outerHTML + ul.outerHTML.replace(/<ul class="games">((?:.|\n)*?<\/li>)(?:.|\n)*<\/ul>/, '<ul class="games">$1</ul>') : '';
      };
      var rec = [].filter.call(d.querySelectorAll('h2'), function (x) { return x.textContent === '直近5試合'; })[0];
      var lead = rec && rec.parentNode.querySelector('p.lead');
      var html = '<div class="wrap"><h2>推しチーム：<a href="/teams/' + oshi + '.html">' + (name ? name.textContent : oshi) + '</a></h2>' +
        (lead ? '<p class="lead">直近5試合 ' + lead.textContent.split('(')[0] + '（左が新しい）</p>' : '') +
        '<div class="cols"><div>' + pick('次の試合', '次の試合') + '</div><div>' + pick('直近5試合', '最新の結果') + '</div></div></div>';
      sec.innerHTML = html.replace(/href="\.\.\//g, 'href="/');
      hero.parentNode.insertBefore(sec, hero.nextSibling);
    }).catch(function () {});
  }
  addOshi();

  // 本文の途中に広告枠を足す（ページ下の広告枠があるページだけ。about / contact / privacy は対象外）
  function addMidSlots(n) {
    var main = document.querySelector('main');
    if (!n || !main || !main.querySelector(':scope > aside.ad')) return;
    var secs = [];
    for (var c = main.firstElementChild; c; c = c.nextElementSibling) {
      if (c.tagName === 'SECTION' && !c.classList.contains('band')) secs.push(c);
    }
    // 区切り = 本文の section の後ろ（最後の section の後ろはページ下の枠があるので除く）
    var gaps = secs.length - 1;
    var picks = [];
    if (gaps >= 1) picks.push(0);
    if (n >= 2 && gaps >= 3) picks.push(gaps - 1);
    for (var i = 0; i < picks.length; i++) {
      var a = document.createElement('aside');
      a.className = 'ad ad-mid';
      a.setAttribute('aria-label', '広告');
      secs[picks[i]].after(a);
    }
  }

  function load(src) {
    var s = document.createElement('script');
    s.async = true;
    s.src = src;
    s.crossOrigin = 'anonymous';
    document.head.appendChild(s);
  }

  // 自動操作のブラウザ（動作確認やスクショ用のツール）と、運営者が自分の端末で除外したときは、
  // アクセス解析も広告も読み込まない（数字を正しくし、広告の無効なインプレッションを防ぐ）。
  // 自分の端末を除外するには一度 ?notrack=1 を付けて開く（?notrack=0 で元に戻す）。端末の localStorage にだけ保存。
  var skip = false;
  try {
    var nt = /[?&]notrack=([01])/.exec(location.search);
    if (nt) { if (nt[1] === '1') localStorage.setItem('svd_notrack', '1'); else localStorage.removeItem('svd_notrack'); }
    skip = localStorage.getItem('svd_notrack') === '1';
  } catch (e) {}
  if (navigator.webdriver || /HeadlessChrome/.test(navigator.userAgent)) skip = true;
  if (skip) return;

  if (SITE.GA_ID) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('config', SITE.GA_ID);
    load('https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(SITE.GA_ID));
  }

  // 広告を出さないページ：読み込み前の中身が少ない道具のページ（選手比較・クイズ・順位シミュレーター・勝敗予想）と、
  // 試合前データ（プレビュー）のページ。アドセンスの「有用性の低いコンテンツ」対策。広告枠の aside は各ツールの目印なので HTML からは消さない
  function noAdPage() {
    if (/\/(compare|quiz|sim|predict)(\.html)?$/.test(location.pathname)) return true;
    var crumb = document.querySelector('main .crumb');
    return !!(crumb && crumb.textContent.indexOf('試合前データ') >= 0);
  }

  if (SITE.ADSENSE_CLIENT && SITE.ADSENSE_SLOT && !noAdPage()) {
    addMidSlots(Math.max(0, Math.min(2, SITE.AD_MID | 0)));
    var slots = document.querySelectorAll('aside.ad');
    if (!slots.length) return;
    load('https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + encodeURIComponent(SITE.ADSENSE_CLIENT));
    for (var i = 0; i < slots.length; i++) {
      var wrap = document.createElement('div');
      wrap.className = 'wrap';
      var label = document.createElement('p');
      label.className = 'ad-label';
      label.textContent = '広告';
      var ins = document.createElement('ins');
      ins.className = 'adsbygoogle';
      ins.style.display = 'block';
      ins.setAttribute('data-ad-client', SITE.ADSENSE_CLIENT);
      ins.setAttribute('data-ad-slot', SITE.ADSENSE_SLOT);
      ins.setAttribute('data-ad-format', 'auto');
      ins.setAttribute('data-full-width-responsive', 'true');
      wrap.appendChild(label);
      wrap.appendChild(ins);
      slots[i].appendChild(wrap);
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    }
  }
})();
