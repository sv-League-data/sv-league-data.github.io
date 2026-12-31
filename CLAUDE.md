# SVリーグ ファンデータ（https://svdataleague.com/）

静的HTMLのサイト。GitHub Pages で main ブランチのルートを公開している。

- `CNAME` と `google-site-verification` の meta タグは消さない。
- デザイン（style.css、黒白金）と HTML 構造は変えず、データだけを更新する。
- 選手ページ（players/*.html）の「スタッツ」欄は、公式の個人ランキング全18項目の順位を載せている。
  手で書き換えず、リポジトリのルートで `python3 tools/player_ranks.py` を実行して更新する
  （公式サイト www.svleague.jp から全項目を取得し、全選手ページを書き換える）。
- `style.css` と `compare/app.js` の読み込みには版番号 `?v=…` が付いている（端末に残った古いCSSで新しいページが崩れるのを防ぐ）。
  この2つを直したら `python3 tools/asset_version.py` を実行して全ページの番号を更新する（match_build.py の最後からも毎回呼ばれる）。
- 個人スタッツの率の下に「成功/本数」を小さく出している（`<small class="cnt">`）。文字は `tools/stat_counts.py` で作り、選手ページは player_ranks.py、
  スタッツランキングと選手名鑑は update.py、もっとランキングのアタック効果率は extras.py、試合ページのサーブ効果率は match_build.py が毎回入れる。手で書き換えない。
  アタック決定率だけ「決定/打数」。サーブ効果率とサーブレシーブ成功率は単純な割り算ではないので「○本中 エース・効果・失点」「○本中 優・良」と内訳で出す（合計/本数にすると率と合わない）。
- 勝敗予想（predict.html、predict/）は Firebase で予想を保存し、毎日の更新で
  `python3 tools/predict_build.py /tmp/svd/data.json` を実行して predict/games.json と predict/ranking.json を作る。
  手順と初回セットアップは predict/README.md、Firestore のルールは firestore.rules。
- 選手名鑑のカードと選手ページのヒーロー欄に、選手本人のインスタ・Xを載せている（`<p class="sns">` / `<div class="sns">…<!--/sns-->`）。
  データは `tools/player_sns.json`（チーム公式サイトの選手紹介に載っているアカウントだけ。なりすまし防止のため推測で足さない）。
  毎日の更新はこの欄に触らない。JSONを直したときや選手ページを作り直したときは `python3 tools/player_sns.py` を実行する（何度実行しても同じ結果）。
- お問い合わせ（contact.html、contact/app.js）は同じ Firebase の `contacts` コレクションに保存する（書き込みのみ、読むのは Firebase コンソール）。
  全ページのフッターに「お問い合わせ」リンクがある。
- アクセス解析（GA4）と広告（アドセンス）は `site.js` の先頭の `SITE` に ID を書くだけで有効になる（空なら何も読み込まない。広告は ADSENSE_CLIENT と ADSENSE_SLOT の両方が必要）。
  自動操作のブラウザ（navigator.webdriver、HeadlessChrome）と、`?notrack=1` で除外した端末（localStorage `svd_notrack`、`?notrack=0` で解除）では GA4 も広告も読み込まない。
  アドセンスのサイト確認用に全ページの head に `google-adsense-account` の meta タグ、ルートに `ads.txt` がある（消さない）。
  全ページの `</head>` 直前に `<script src="/site.js" defer>`、`</main>` 直前に広告枠 `<aside class="ad" aria-label="広告"></aside>` がある
  （about / contact / privacy には広告枠を置かない）。新しいページを作るときも同じ2行を入れる。
  選手比較・クイズ・順位シミュレーター・勝敗予想・試合前データ（プレビュー）のページには `site.js` が広告を出さない（`noAdPage`、HTMLの広告枠は目印として残す）。
  広告は1ページ3枠まで: ページ下の1枠に加え、`site.js` が本文の section の間に最大2枠を足す（`SITE.AD_MID`、0にすると下の1枠だけに戻る）。HTMLに広告枠を手で増やさない。
- 全ページの本文の下（広告枠の上）に「このページをシェア」（X・LINE）を `site.js` が入れる（about / contact / privacy は除く）。
  サイトのXアカウントを `SITE.X_ACCOUNT` に書くと「Xでフォロー」ボタンとフッターの「公式X」リンクも出る。フッターの「公式X」は全ページに出る。HTMLには手で足さない。
- プライバシーポリシーは `privacy.html`。外部サービスを増やしたら「外部送信について」の表にも足す。
- 共有画像（OGP）と構造化データ（JSON-LD）は `python3 tools/seo_build.py` で全ページに入れる（何度実行しても同じ結果）。
  画像は `ogp/`（1200x630、選手・チーム・各ページ）、JSON-LD は head の `<!--ld-->…<!--/ld-->` の間。毎日の更新はこの部分に触らない。
  選手やチームのページを増やした・作り直したときに実行する。新しいページも head に og/twitter の meta があれば自動で対象になる。
- 試合ごとの結果ページ（games/<id>.html）と結果一覧（men-results.html / women-results.html）は `python3 tools/match_build.py /tmp/svd/data.json` で作る。
  update.py の最後から毎回呼ばれ、終わった試合の公式記録を取って games/data/<id>.json に保存する。
  保存済みの試合も毎回公式と照合し（`recheck`、14日以内の試合は毎回、それより前は14日に1回）、公式記録の訂正があれば試合ページ・チーム・選手・ベスト6まで直す。
  出力の `recheck:` 行に訂正した試合IDと項目が出る。新しい試合がなくても訂正があればコミットする。
  男子・女子・チームページの結果のスコアは試合ページへのリンクになる（update.py が作り直しても match_build.py が付け直す）。手で書き換えない。
  チームページの「直近5試合」欄（`<!--recent-->…<!--/recent-->`、各試合にトップの「今日の結果」と同じ開閉式のチームスタッツ付き）と、試合ごとのスコア入り共有画像（ogp/games/<id>.png、一度作ったら、セットスコアの訂正がない限り作り直さない）も match_build.py が作る。
- サイドアウト率・ブレイク率（公式ライブスコアの1点ごとの記録から集計）も match_build.py が出す。試合ごとに一度取って（記録の訂正があれば取り直して）games/data/<id>.json の `rally` に保存し（`g`・`hc`・`ac`・`date` も一緒に保存）、
  試合ページの「チーム記録」の下に表を出し、チームページに保存済み全試合の通算とリーグ内順位（`<!--rally-->…<!--/rally-->`）を入れる。手で書き換えない。
- 選手レーティング（10点満点、計算は `tools/rating.py`）を試合ページの個人記録の「評価」列に出し、`best7.html`（今週のベスト6、男女別・最大8週）を match_build.py が毎回作る。
  名目は「ベスト6」だが選ぶのはリベロを含む7人（S1・OH2・MB2・OP1＋L1）。週間MVPはその7人の中の最高評価。プレー量が少ない選手は選ばない（`rating.py` の `MIN_PER_GAME`、出場1試合あたり OH・OP 打数8、MB 打数4、L 受数8、S 2セット）。
  ポジションは players.html のカードの `data-p` から読む。トップの「今日の結果」欄の下にもベスト6へのリンクがある。計算方法を変えたら best7.html の「計算方法」欄も直す。
- 14日以内のこれからの試合には、同じ games/<id>.html に試合前データ（プレビュー、`tools/preview.py`）を match_build.py が毎回作る。試合が終わると結果ページに置き換わる。
  トップ・男子・女子・チームページの「次の試合」の時刻がプレビューへのリンクになる（update.py が作り直しても match_build.py が付け直す）。
- チームページの「チームの特徴」（6項目の偏差値レーダー、`<!--style-->…<!--/style-->`）も preview.py の team_style を match_build.py から毎回呼んで作る。手で書き換えない。
- トップページの「今日の結果」欄（`<!--latest-->…<!--/latest-->`）も match_build.py が毎回作り直す。今日（日本時間）に試合があれば今日、なければ最新の結果の日を男女別に出す。
  試合中の試合は fetch.py が `live`（例 "1-1"）に入れて hs/as_ を空にするので、結果としては扱われず「試合中」と表示される。
- 順位シミュレーター（sim.html、sim/app.js）は、現在の順位 `sim/standings.json`（match_build.py が毎回作る）と今後の試合 `predict/games.json` を読み、
  選んだ結果で順位を出し直す（並び順は勝利数 → 勝点 → セット率。選んだ結果は端末の localStorage にだけ保存）。
- 順位シミュレーターの「チャンピオンシップ進出確率」（sim/odds.js）は、同じ sim/standings.json と predict/games.json をブラウザで読み、残り試合を1万回シミュレーションする（CS進出は男子が上位6、女子が各地区上位3＋残り8チームの上位2。ほかに1位・地区1位の確率）。
  1チームの試合数は odds.js 先頭の `TOTAL`（男子44・女子38）。毎日の更新は不要。
- 選手比較（compare.html、compare/app.js）は players.html と players/<id>.html をブラウザで読んで並べるだけ（専用データなし、毎日の更新は不要）。
  選手ページの `.stat-row` と `.bar`（`.pos` / `.who b` / `.val` / `.val .cnt`）の形を変えると比較が壊れるので注意。`?a=<ID>&b=<ID>` で共有できる。
- match_build.py は `tools/extras.py` も毎回呼ぶ。選手ページの「最近の試合」（`<!--games-->…<!--/games-->`、直近10試合）、
  men-more.html / women-more.html（1セットあたり得点・アタック効果率などのランキング、stats ページからリンク）、
  predict.html の「サイトの予想 vs みんなの予想」（`<!--model-->`、翌日までの試合のサイト予想を predict/model.json に記録し上書きしない）、
  試合プレビューの「この試合の勝敗によるCS進出確率」（4000回シミュレーション）を作る。手で書き換えない。
- sim/odds.js は勝利数だけで決まる「CS確定」「消滅」も表に出す。
- 推しチーム：チームページの見出しの下に「推しチームに登録」ボタンを `site.js` が出し（端末の localStorage `svd_oshi` にだけ保存）、
  トップのヒーローの下にそのチームの次の試合・最新の結果を、チームページの「次の試合」「直近5試合」から読んで出す。HTMLには手で足さない。
- 選手名のローマ字表記を選手ページの名前の下（`<p class="roma">…</p><!--/roma-->`）と選手名鑑の検索語（data-q の ` |` 以降）に入れている。
  データは `tools/player_roma.json`（Wikidata の英語ラベル。日本語版Wikipediaに記事があり、バレーボール選手で、記事に今のチーム名が出る選手だけ。推測で足さない）。
  作り直すときは `python3 tools/player_roma_lookup.py`（ja.wikipedia.org と www.wikidata.org に接続）→ `python3 tools/player_roma.py`（何度実行しても同じ結果）。毎日の更新はこの欄に触らない。
- 観戦ガイド・チケット発売日（tickets.html）は `python3 tools/tickets.py` で作る（match_build.py の最後から毎回呼ばれる。失敗しても他の更新は止めない）。
  `tools/tickets_fetch.py` がチケットV（ticket-v.jp、リーグ公式のチケット販売サイト）の各クラブのホームゲーム一覧と試合ごとの販売期間を取り、tickets/data.json に保存する
  （試合IDは svleague.jp と同じ。取り直しは45日以内の試合が20時間ごと、それより先は70時間ごと）。
  チケットVは終わった販売枠をページから消すので、前回の記録にあった終了済みの枠は残す（消すと「FC先行」の最初の開始日が後ろにずれる）。
  終わった試合（games/season.json に結果がある、または開始から3時間たった試合）は、当日でも発売中・チーム別の表に出さない（チケットVが試合後に販売枠を消し「未発表」と誤って出るため）。
  チケットVにまだ販売情報が出ていない試合は `tools/tickets_manual.json`（クラブ公式サイトで発表済みの発売日。手で調べて足す、推測で書かない）を使い、ページに※印を付ける。
  クラブのチケット案内ページのリンクは `tools/tickets_clubs.json`。
  tickets.py は、トップ・男子・女子・チームページの「配信・放送」の帯の下に次のチケット発売の帯（`<!--tk-->…<!--/tk-->`）を、試合前データの見出し欄に発売日・状態とチケットVへのリンクを入れる。手で書き換えない。
  「すべて・男子・女子」の切り替えボタンと、その CSS・JS は tickets.html に直接書いてある。tickets.py が日付のまとまり・行・チーム欄に付ける `data-g`（men / women）と、
  片方だけ0件のときの文の `data-only` を見て出し分けるので、表の作りを変えるときはこの印を残す。
  全ページのメニューに「観戦・チケット」がある（match_build.py のヘッダーにもある）。
- チームページの「今季の対戦成績」（`<!--h2h-->…<!--/h2h-->`、`section#h2h`）は `tools/h2h.py` で作る（match_build.py から毎回呼ばれる。失敗しても他の更新は止めない）。
  今季レギュラーシーズン（2026年10月〜2027年4月、ラベルに「第N節」がある試合）の全日程・結果を `games/season.json` に月ごとに保存し、
  data.json にある月はそれで上書き、それ以外の月だけ公式の日程ページから取る（未取得の月、結果が入っていない過去の試合がある月は1日1回、先の月は7日ごと）。
  相手ごとの勝敗・勝点・セット数・各試合のスコア（試合ページへのリンク。試合ページが無い試合は公式の試合詳細へ）と残りの対戦日、
  ホーム/アウェイ・フルセット・ストレートの内訳、全試合の日程・結果（折りたたみ）を出す。手で書き換えない。
- 選手クイズ（quiz.html、quiz/app.js）は `quiz.json` を読み、リーグ（男女ミックス・男子・女子）と難易度（初級・中級・上級）で10問を出す（結果はXでシェア、端末には何も保存しない）。
  quiz.json は `python3 tools/quiz_build.py` が players.html の選手カードから作る（match_build.py の最後から毎回呼ばれる。失敗しても他の更新は止めない。何度実行しても同じ結果）。
  初級は五輪代表と総得点上位15人、中級は得点のある選手と外国籍選手の国籍、上級は控え選手・出身高校・背番号・チーム内の身長比べ。手で書き換えない。トップの「SVリーグ選手クイズ」欄からリンク。
- 個人ページがない選手のページは `python3 tools/player_pages.py` で作る（名鑑のカードがチームページを指している選手が対象。何度実行しても同じ結果）。
  プロフィールは `tools/player_profiles.json`（リーグ公式・クラブ公式の発表だけ。推測で足さない）。JSON に無い選手は作らずに名前を表示する。
  新加入選手は、名鑑（players.html）とチームページの表に足す → JSON に書く → player_pages.py → player_ranks.py → 毎日の更新（update.py）→ player_sns.py → player_roma.py → seo_build.py の順。
  公式記録の名前が名鑑と違う選手は JSON の `official` に公式の名前を書く（player_ranks.py・match_build.py・update.py が照合に使う）。
  個人ページがない選手は、ランキングや試合ページでリンクが付かず、今週のベスト6の選考にも入らない。
- 選手ページの title・description・og/twitter の title と description は `python3 tools/player_meta.py` がヒーロー欄（チーム・背番号・ポジション・身長・最高到達点）から作る
  （「選手名(チーム略称) 身長○cm・ポジション・成績」。検索で「選手名 身長」「選手名 成績」と探されるため。日々変わる数字は入れない。何度実行しても同じ結果。player_pages.py の最後からも呼ばれる）。
  体重は公式の発表がないので載せない。手で書き換えない。
- データの見方・計算方法（guide.html）は、独自の数字（サイドアウト率・ブレイク率、レーティング、ベスト6、勝つ確率、CS進出確率、チームの特徴）の解説ページ。手で書いた読み物で、毎日の更新は触らない。
  計算方法を変えたら、best7.html の「計算方法」欄と一緒にこのページも直す。フッターの「データの見方・計算方法」リンクは `site.js` が全ページに入れる。
