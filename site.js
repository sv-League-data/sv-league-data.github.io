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
    ADSENSE_SLOT: '',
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
  addShare();
  addFooterX();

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

  if (SITE.GA_ID) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('config', SITE.GA_ID);
    load('https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(SITE.GA_ID));
  }

  if (SITE.ADSENSE_CLIENT && SITE.ADSENSE_SLOT) {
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
