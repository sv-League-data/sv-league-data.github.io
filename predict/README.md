# 勝敗予想（predict.html）

ファンが試合ごとに勝つチームを予想し、的中数・的中率でランキングするページ。

- 試合一覧と集計は静的ファイル：`predict/games.json`、`predict/ranking.json`（毎日の更新で `tools/predict_build.py` が作る）
- 予想とニックネームの保存は Firebase（Cloud Firestore ＋ 匿名ログイン、無料の Spark プラン）
- 締め切りは試合開始時刻。開始後に出された・変えられた予想は集計で数えない
- のちの応援チャットやMVP投票も、同じ Firebase プロジェクトにコレクションを足して載せられる

## 初回セットアップ（1回だけ）

1. https://console.firebase.google.com/ でプロジェクトを作る（Googleアナリティクスはオフでよい）
2. 「プロジェクトの設定」→「マイアプリ」でウェブアプリ（`</>`）を追加し、表示された `apiKey`・`authDomain`・`projectId`・`appId` を `predict/config.js` に貼る
3. 「Authentication」→「始める」→「ログイン方法」で「匿名」を有効にする
4. 「Authentication」→「設定」→「承認済みドメイン」に `svdataleague.com` を追加する
5. 「Firestore Database」→「データベースを作成」（本番モード、ロケーションは asia-northeast1 など）
6. Firestore の「ルール」タブに、リポジトリの `firestore.rules` の中身を貼って「公開」

## 毎日の更新

fetch.py のあと、リポジトリのルートで:

    python3 tools/predict_build.py /tmp/svd/data.json

試合の追加・結果の反映・採点をして、`predict/games.json` と `predict/ranking.json` を書き換える（変化がなければ書かない）。

## Firebase SDK（predict/firebase.js）

Firebase JS SDK から使う関数だけを1ファイルにまとめたもの。作り直すときは:

    npm i firebase@13.5.1 esbuild
    # entry.js: predict/app.js で使う関数(initializeApp, getAuth, onAuthStateChanged, signInAnonymously,
    #           getFirestore, doc, getDoc, setDoc, getDocs, collection, query, where, serverTimestamp)を export する
    npx esbuild entry.js --bundle --format=esm --minify --legal-comments=eof --outfile=predict/firebase.js

## お問い合わせフォーム（contact.html）

同じ Firebase プロジェクトの `contacts` コレクションに保存する。`firestore.rules` を更新したら、Firestore の「ルール」タブに貼り直して「公開」する。
届いた内容は Firebase コンソール →「Firestore Database」→「データ」→ `contacts` で読む（サイトからは誰も読めない）。
