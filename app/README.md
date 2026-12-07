# 集金ボット M1（Webhook土台＋レシート読み取り）

## できること
- LINEグループでレシート写真を受け取ると、Geminiで品目まで読み取り、割り勘案を返す
- 領収書・電子レシート・注文履歴・決済完了画面のスクリーンショットにも対応（2026-12-07追加、未デプロイ）。品目が読めない合計のみの画面は、合計を均等割りする
- テキストで「4人」のように送ると割り勘の人数を設定できる（未指定なら発言した人数）
- 署名検証つき。読み取りはバックグラウンド処理で、まず「読み取り中です…」と返す

## デプロイ手順（Render）

### 1. GitHubに置く
1. GitHubで新規リポジトリを作成（名前は例: shukin-bot、公開/非公開どちらでも可）
2. このフォルダの中身をすべてリポジトリのルートにアップロード
   （GitHubのWeb画面で「uploading an existing file」からドラッグ&ドロップでOK）

### 2. Renderでサービスを作る
1. Renderのダッシュボードで「New」→「Blueprint」を選ぶ
2. 1のリポジトリを接続すると、render.yaml を読み取って Web Service が作られる
3. 環境変数の入力を求められるので3つを設定:
   - `LINE_CHANNEL_ACCESS_TOKEN` … LINE Developers「Messaging API設定」タブで発行した長期トークン
   - `LINE_CHANNEL_SECRET` … LINE Developers「チャネル基本設定」タブの値
   - `GEMINI_API_KEY` … Google AI Studioで発行したGeminiのAPIキー
4. デプロイが終わると `https://（サービス名）.onrender.com` のURLが発行される

### 3. LINE側の設定
1. LINE Developersコンソール → チャネル →「Messaging API設定」タブ
2. Webhook URL に `https://（サービス名）.onrender.com/webhook` を入力して更新
3. 「Webhookの利用」をON、「検証」ボタンで成功を確認
4. 同タブの「グループチャットへの参加を許可する」をON
5. LINE Official Account Manager で「あいさつメッセージ」と「応答メッセージ」をOFF
   （ボットの返信と二重になるのを防ぐ）

### 4. テスト
1. テスト用LINEグループを作り、公式アカウントを招待
2. 「4人」と送信 → 設定メッセージが返る
3. レシート写真を送信 → 「読み取り中です…」のあと、品目別・1人あたりの金額が届く

## 注意
- Render無料枠は15分アクセスがないとスリープします。再起動に30秒〜1分ほどかかり、
  その間の最初のメッセージは反応が遅れたり失敗したりすることがあります（初期は許容、という方針）。
- 状態（人数設定など）はサーバーのメモリ内のみ。再起動でリセットされます。
- プッシュ送信はLINEの通数課金対象です。概算カウンタは `GET /` の counters で確認できます。

## ファイル構成
- `main.py` … Webhook受信・振り分け・結果整形
- `line_api.py` … LINE APIの最小クライアント（画像取得/リプライ/プッシュ）
- `receipt_ai.py` … Geminiでレシートを品目JSONに読み取り
- `splitter.py` … 品目別割り勘の計算（試作split.pyのライブラリ化）
- `render.yaml` … RenderのBlueprint定義
