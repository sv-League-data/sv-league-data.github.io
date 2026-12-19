/* アクセス解析（Googleアナリティクス4）と広告（Googleアドセンス）の設定。
   IDが空のあいだは何も読み込まず、広告枠も表示しない。
   - GA_ID:          GA4の測定ID（例: G-XXXXXXXXXX）
   - ADSENSE_CLIENT: アドセンスのサイト運営者ID（例: ca-pub-1234567890123456）
   - ADSENSE_SLOT:   広告ユニットのID（数字。ディスプレイ広告・レスポンシブで作成） */
(function () {
  var SITE = {
    GA_ID: 'G-CFSDFNSC7S',
    ADSENSE_CLIENT: 'ca-pub-6685902407461823',
    ADSENSE_SLOT: ''
  };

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
