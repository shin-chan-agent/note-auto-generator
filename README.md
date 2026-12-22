# Note AI Agent

Gemini APIとGitHub Actionsを使って、AI関連のnote記事を自動生成するシステムです。

## 主な機能

- AI関連note記事の自動生成
- テーマ×切り口の自動選択
- AIによるテーマ×切り口の適合性判定
- AIサービスに関する知識の整理（Web検索によるリアルタイム確認は行いません）
- AI知識データベース（以下、DB）による情報管理
- 過去記事との重複チェック
- 品質・SEO評価
- 自動リライト
- 完成記事の保存
- 完成・エラー時のメール通知
- GitHub Actionsによる自動実行

## 必要なもの

- GitHubアカウント
- Gemini APIキー
- SMTP対応のメールアカウント

---

## セットアップ手順

### 1. リポジトリを用意する

このシステムを自分のGitHubリポジトリにアップロードします。

### 2. `user_config.py` を設定する

購入後に主に変更するのは `user_config.py` です。記事の方向性、テーマ、切り口、AIサービス、文字数、品質基準などを設定できます。

- **`NOTE_CONCEPT`**: 作成するnote記事全体のコンセプトを設定します。自分が作りたいnoteの方向性に合わせて変更してください。
  ```python
  NOTE_CONCEPT = """ AIを活用した仕事効率化やAIツールの実践的な使い方を、 初心者にも分かりやすく解説するnote """
  ```
- **`THEMES`**: 記事のテーマを設定します（複数設定可）。
  ```python
  THEMES = [ "AIツール活用", "AI×仕事効率化", "AI副業", "AI×SNS", ]
  ```
- **`ANGLES`**: 記事の切り口を設定します。テーマと組み合わせて記事企画を作成し、AIが記事として成立するかを判定して不適切な組み合わせを除外します。
  ```python
  ANGLES = [ "始め方", "初心者向けの使い方", "ツールの選び方", "活用アイデア", "失敗しやすいポイント", ]
  ```
- **`AI_SERVICES`**: 記事作成時に扱うAIサービスを名称のみで設定します。Geminiの学習済み知識から整理し、AI知識DBで管理します。
  ```python
  AI_SERVICES = [ "ChatGPT", "Gemini", "Claude", ]
  ```
  > **注意**: Web検索・Google Search groundingは使用しないため、最新のモデル名・料金・提供状況をリアルタイムに検証する機能ではありません。料金や提供状況を記事に掲載する場合は、公式サイトで別途確認してください。

### 3. 記事の文字数を設定する

以下の3項目で記事の文字数を設定します。

```python
ARTICLE_MIN_LENGTH = 5000
ARTICLE_TARGET_LENGTH = 8000
ARTICLE_MAX_LENGTH = 10000
```

- **`ARTICLE_MIN_LENGTH`**: 許容する最低文字数。下回った記事は採用されず再生成されます。
- **`ARTICLE_TARGET_LENGTH`**: AIが目標とする文字数（生成時の目安）。
- **`ARTICLE_MAX_LENGTH`**: 許容する最大文字数。超えた記事は採用されず再生成されます。

### 4. 品質設定を行う

```python
MIN_SCORE = 90
MIN_SEO_SCORE = 90
MAX_REWRITE = 3
MAX_RETRY = 3
```

- **`MIN_SCORE`**: 品質スコアの合格基準（100点満点／初期値: `90`）。
- **`MIN_SEO_SCORE`**: SEOスコアの合格基準（100点満点／初期値: `90`）。
- **`MAX_REWRITE`**: 品質基準を満たさない場合の自動リライト最大回数（初期値: `3`）。
- **`MAX_RETRY`**: Gemini APIなどでエラーが発生した場合の再試行回数（初期値: `3`）。

### 5. GitHub Secretsを設定する

GitHubリポジトリの以下の画面から設定します。

`Settings` → `Secrets and variables` → `Actions`

### 6. Gemini APIを設定する

以下のSecretを登録します。

- **`GEMINI_API_KEY`**: Google AI Studioなどで取得したGemini APIキーを入力します。記事生成、品質評価、リライト、AIサービスに関する知識の整理などに使用されます。

> **注意**: Web検索・Google Search groundingは使用しません。APIキーは `user_config.py` やPythonファイルに直接記載しないでください。

### 7. メール設定を行う

以下の6項目をGitHub Secretsに登録します。

- **`SMTP_SERVER`**: メール送信用SMTPサーバーのアドレス（例: `smtp.example.com`）
- **`SMTP_PORT`**: SMTP通信に使用するポート番号（例: `587`）
- **`SMTP_USER`**: SMTP認証ユーザー名（サービスによりメールアドレス）
- **`SMTP_PASSWORD`**: SMTP認証パスワード（サービスにより専用アプリパスワード）
- **`SENDER_EMAIL`**: 生成完了メールやエラー通知メールの送信元メールアドレス
- **`RECIPIENT_EMAIL`**: 生成完了メールやエラー通知メールの受信先メールアドレス（送信元と同一可）

### 8. GitHub Actionsを実行する

- 手動実行: `Actions` → `Note AI Agent`
- 自動実行: 設定されたスケジュールに従って実行されます。

---

## ファイル構成・データ管理

### 9. 生成された記事

以下のパスに保存され、設定したメールアドレスにも送信されます。

```text
generated/
└─ 年/
   └─ 月/
      └─ YYYYMMDD_HHMMSS/
         └─ article.md
```

### 10. AI知識DB（データベース）

- **保存先**: `utils/ai_knowledge.json`
- 初期状態は空です。Geminiの学習済み知識からAIサービス情報を整理し、DBを更新します（Web検索・Google Search groundingによるリアルタイム確認や公式検証は行いません）。

### 11. テーマ・切り口の管理

- **保存先**: `main_system/combination_history.json`
- AIが成立しないと判定した組み合わせを除外し、有効な組み合わせを使用します。連続使用を避けるよう履歴管理され、全有効組み合わせを使い切ると新しいサイクルが開始されます。

### 12. 記事履歴

- **保存先**: `main_system/article_history.json`
- 過去に生成した記事の情報を保存し、重複回避に使用します。

---

## 13. 無料での運用について

外部の有料サービスへの加入なしで構築・運用できる構成です。ただし、Gemini APIやGitHub Actionsなどの無料枠・利用条件は変更される場合があるため、実際の利用時は各サービスの最新条件を確認してください。

---

## トラブルシューティング

### 記事が生成されない

GitHub Actionsの実行ログを確認し、以下を見直してください。

- `GEMINI_API_KEY`
- Gemini APIの利用状況
- GitHub Secretsの設定
- `user_config.py` の設定

### メールが届かない

以下のSecretsを確認してください。

- `SMTP_SERVER`
- `SMTP_PORT`
- `SMTP_USER`
- `SMTP_PASSWORD`
- `SENDER_EMAIL`
- `RECIPIENT_EMAIL`
- SMTPサービス側の認証方式やアプリパスワードの要否

### 記事生成が繰り返し失敗する

- GitHub Actionsのログからエラー内容を確認してください。
- 品質スコア・SEOスコアが基準未満の場合は自動リライトが実行されます。
- Gemini APIの利用上限に達した場合はワークフローを強制終了します（利用可能になるまで開始できない場合があります）。
