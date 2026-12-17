# 設計書

要件は `docs/requirements.md` にある。この文書は、要件を満たすための構成・データ・処理・品質の契約を定める。
API は `docs/api-design.md`、画面は `docs/ui-design.md` に分ける。各 Issue の受け入れ条件はこれらと矛盾してはならない。

## 1. 全体構成

```text
                      ┌───────────────────────── Cloudflare ─────────────────────────┐
 閲覧者 ── HTTPS ───▶ │ Worker（Hono）                                               │
                      │  ├ Static Assets: 閲覧画面・管理サイト（React、Vite でビルド） │
                      │  ├ /api/public/*   誰でも                                    │
 オーナー ─ Access ─▶ │  ├ /admin/*, /api/admin/*   Access + JWT 検証                 │
                      │  └ /api/internal/*  Actions だけ（共有トークン）              │
                      │ D1: 設定・記事のメタデータ・集計結果                          │
                      └──────────────┬───────────────────────────▲───────────────────┘
                     workflow_dispatch│                           │ 設定の取得・結果の登録
                                      ▼                           │
                      ┌──────────── GitHub Actions: analyze.yml ──┴──┐
                      │ 1. 設定を取得  2. Qiita・Zenn から記事を取得 │
                      │ 3. 本文を抽出  4. Sudachi で解析・集計       │
                      │ 5. 結果を登録                                │
                      └──────────────────────────────────────────────┘
```

Sudachi は Worker の中では動かさない。辞書が数十 MB あり、Worker のサイズ上限を超えるためである。
解析は GitHub Actions で行い、ワードクラウドはブラウザが頻度から描く。Worker は設定と頻度を配るだけにする。

### 1.1 ディレクトリ

```text
analysis/            Python。記事の取得、本文の抽出、Sudachi の解析、集計、結果の登録
  src/tech_blog_wordcloud/
  tests/             small・medium
web/                 TypeScript。Bun のワークスペース
  worker/            Hono の Worker。API と Static Assets の配信
  app/               React。閲覧画面と管理サイト（Vite でビルドし、Static Assets にする）
  migrations/        D1 のマイグレーション（SQL）
acceptance/          Acceptance Test（Playwright と pytest）。確定後は編集しない
docs/                要件定義書と設計書
.github/workflows/   CI・解析・デプロイ・ミューテーション
```

## 2. 技術スタック

| 領域           | 技術                                                                                   |
| -------------- | -------------------------------------------------------------------------------------- |
| 解析           | Python 3.13、uv、SudachiPy 0.7 系、SudachiDict-core（V1 形式）、httpx、selectolax（HTML） |
| Worker         | TypeScript、Hono、Cloudflare Workers、D1、Bun（パッケージ管理とスクリプト）             |
| 画面           | React、Vite、wordcloud2.js、Noto Sans JP（Web フォント）                                |
| テスト         | pytest、Vitest（`@cloudflare/vitest-pool-workers` を含む）、Playwright、axe              |
| ミューテーション | StrykerJS（Vitest ランナー）、mutmut（Python）                                         |

ライブラリの版は lockfile（`uv.lock`、`bun.lock`）で固定し、CI は lockfile を変えずに入れる（`uv sync --locked`、`bun install --frozen-lockfile`）。

## 3. データ

### 3.1 D1 のテーブル

| テーブル               | 主な列                                                                 | 内容                         |
| ---------------------- | ---------------------------------------------------------------------- | ---------------------------- |
| `settings`             | `qiita_user_id`、`zenn_username`、`updated_at`                         | 1 行だけ                     |
| `included_pos`         | `pos`                                                                  | 数える品詞の大分類           |
| `excluded_words`       | `word`、`created_at`                                                   | 除外語（正規化形）           |
| `user_dictionary`      | `surface`、`reading`、`normalized_form`、`pos`（`proper`・`common`）、`created_at` | ユーザー辞書                 |
| `articles`             | `id`、`source`（`qiita`・`zenn`）、`source_id`、`title`、`url`、`published_at` | 記事のメタデータ。本文は保存しない |
| `clouds`               | `unit_type`、`unit_key`、`label`、`article_count`、`total_tokens`、`distinct_tokens`、`words`（JSON）、`analyzed_at` | 単位ごとの集計結果 |
| `analysis_runs`        | `id`、`reason`（`schedule`・`manual`・`settings`）、`requested_at`、`github_run_id` | 起動の記録 |

`included_pos` の初期値は マイグレーションで 名詞・動詞・形容詞・形状詞 の 4 行を入れる。

本番の D1 は作成済みである（2026-12-17、リージョン APAC）。ID は秘密情報ではないので `wrangler.jsonc` に書く。

| 項目            | 値                                     |
| --------------- | -------------------------------------- |
| `database_name` | `tech-blog-wordcloud`                  |
| `database_id`   | `046bf05c-7c82-4832-913c-d58eafc12023` |
| `binding`       | `DB`                                   |

### 3.2 単位の識別子

| 種類      | `unit_type` | `unit_key`                    | 表示名の例           |
| --------- | ----------- | ----------------------------- | -------------------- |
| 全記事    | `all`       | `all`                         | 全記事               |
| 媒体      | `source`    | `qiita`・`zenn`               | Qiita                |
| 年        | `year`      | `2025` など                   | 2025年               |
| 記事      | `article`   | `qiita:<id>`・`zenn:<slug>`   | 記事のタイトル       |

`words` は `[["語", 頻度], ...]` の配列で、頻度の降順、同じ頻度なら語の Unicode のコードポイント順に並べ、上位 300 語までにする。

### 3.3 結果の置き換え

解析の結果は、1 回の登録で `articles` と `clouds` をまとめて置き換える（D1 の batch で 1 つのトランザクションにする）。
途中で失敗したときは前回の結果が残る。取得に失敗した媒体があれば、その媒体の記事と単位は前回のものを残す（FR-4）。

## 4. 解析の処理

### 4.1 取得

| 媒体  | 一覧                                                            | 本文                                  |
| ----- | --------------------------------------------------------------- | ------------------------------------- |
| Qiita | `GET https://qiita.com/api/v2/users/<id>/items?page=<n>&per_page=100` | 一覧の `rendered_body`（HTML）        |
| Zenn  | `GET https://zenn.dev/api/articles?username=<name>&order=latest&page=<n>` | `GET https://zenn.dev/api/articles/<slug>` の `article.body_html` |

- Qiita はトークン無しで 1 時間に 60 回まで要求できる（応答ヘッダー `rate-limit` で確認した）。100 件ずつ取るので、記事 300 本でも 3 回で済む。
  `private: true` の記事は除く。
- Zenn の一覧は `next_page` が `null` になるまでたどる。`zenn.dev/api` は公式に公開された API ではないため、
  応答の形が想定と違うときは Zenn の取得を失敗として扱い、Qiita だけで続ける。
- どちらも、1 件の要求は応答の最後まで含めて 30 秒で打ち切る。要求の間隔は 1 秒以上空ける。
  User-Agent にプロジェクト名とリポジトリの URL を入れる。

### 4.2 本文の抽出

HTML から次の要素を取り除いてから、文字列を取り出す。要素ごとに改行で区切り、語が要素をまたいでつながらないようにする。

| 除くもの       | Qiita（`rendered_body`）                 | Zenn（`body_html`）                       |
| -------------- | ---------------------------------------- | ----------------------------------------- |
| コードブロック | `pre`、`div.code-frame`                  | `pre`、`div.code-block-container`         |
| インラインコード | `code`                                 | `code`                                    |
| 数式           | `.math`、`script[type^="math/"]`         | `.katex`、`embed-katex`                   |
| 画像           | `img`、`figure` の画像                   | `img`、`figure` の画像                    |
| 埋め込み       | `iframe`、`.embed-*`、`blockquote.twitter-tweet` | `iframe`、`.embed-block`、`span.embed-block` |
| URL            | テキスト中の `http://`・`https://` で始まる文字列 | 同じ                                     |

セレクタの正確な名前は、創作した記事を各媒体で書いたときの HTML の形に合わせて実装の Issue で確かめ、テストのフィクスチャに残す。

### 4.3 形態素解析

- SudachiPy の分割モード C。システム辞書は SudachiDict-core。
- ユーザー辞書は、D1 の `user_dictionary` から CSV を作り、SudachiPy のユーザー辞書のビルド機能でバイナリにして読み込む。
  CSV の列の形は SudachiDict の V1 形式に合わせ、実装の Issue で確かめる。
- 語の判定:
  1. 品詞の大分類（`part_of_speech()[0]`）が `included_pos` に含まれる
  2. 正規化形（`normalized_form()`）が `excluded_words` に含まれない
  3. 正規化形が空白だけ、記号だけ、数字だけ、ひらがな 1 文字ではない
- 数えるのは正規化形である。

### 4.4 集計

各記事の語の頻度を数え、単位ごとに足し合わせる。統計は次のとおり。

| 統計       | 定義                                         |
| ---------- | -------------------------------------------- |
| 記事数     | 単位に含まれる記事の数                       |
| 延べ語数   | 4.3 の判定を通った語の延べ数                 |
| 異なり語数 | 4.3 の判定を通った語の種類の数               |
| 解析した日時 | 結果を登録した日時（UTC で保存し、画面は日本時間で表示） |

### 4.5 起動

`analyze.yml` は次の 3 つで起動する。`concurrency` を 1 つのグループにし、後から起動したものが先のものを取り消す（FR-28）。

| きっかけ           | 方法                                                                          |
| ------------------ | ----------------------------------------------------------------------------- |
| 毎朝 6:00 JST      | `schedule: cron: "0 21 * * *"`                                                |
| 今すぐ更新・設定の保存 | Worker が GitHub の API で `workflow_dispatch` を呼ぶ。入力 `reason` を渡す |
| 手動               | GitHub の画面から `workflow_dispatch`                                         |

Worker が使う GitHub のトークンは、このリポジトリだけに `Actions: Read and write` を持つ fine-grained PAT とし、Worker の secret に置く。

## 5. ワードクラウドの描画

- wordcloud2.js で `<canvas>`（1280×720）に描く。回転しない（`rotateRatio: 0`）、配置の候補を混ぜない（`shuffle: false`）。
  同じ語と頻度、同じ上限なら、毎回同じ画像になる（試作で、2 回描いた PNG が一致することを確かめた）。
- 文字の大きさは、頻度を最小から最大の間で 0〜1 にし、平方根をとって 14px〜120px に割り当てる。
- 色は colormap `cool`。順位 `r`（0 始まり）、語数 `n` に対し `t = r / max(n - 1, 1)`、色は `rgb(255t, 255(1 - t), 255)`。
- 背景は `#0b1020`（濃紺）。`cool` の色はどれも明るく、白い背景では水色が読みにくいためである。
- フォントは Noto Sans JP（太字）。読み込みが終わってから描く。
- PNG は `canvas.toBlob` で作り、ファイル名は `wordcloud-<unit_type>-<unit_key>-<語数>.png` とする（`:` は `-` に置き換える）。

## 6. セキュリティ

| 対象           | 対策                                                                                                   |
| -------------- | ------------------------------------------------------------------------------------------------------ |
| 管理サイト     | Cloudflare Access のアプリケーションで `/admin*` と `/api/admin/*` を保護し、許可はオーナーのメールアドレス 1 つ |
| 管理用 API     | Worker が `Cf-Access-Jwt-Assertion` を、チームのドメインの公開鍵と AUD で検証する。失敗は 403               |
| 内部 API       | `Authorization: Bearer <ANALYSIS_INGEST_TOKEN>` を定数時間で比較する。失敗は 401                          |
| プレビュー URL | `wrangler.jsonc` で `preview_urls: false`、`workers_dev: true` を明示する                                 |
| 設定値         | 本番に渡してはならない値を `wrangler.jsonc` の既定環境に置かない。開発用は `.dev.vars`（ADR-0075）        |
| 入力           | 管理用 API の入力は zod で検証する。語は 1〜50 文字、前後の空白を除き、NFKC で正規化する                  |

## 7. 品質と CI

### 7.1 ワークフロー

| ワークフロー             | きっかけ                    | 内容                                                         |
| ------------------------ | --------------------------- | ------------------------------------------------------------ |
| `ci-pull-request.yml`    | `pull_request`（path filter なし） | 下表の検査をすべて行う。必須チェックはこのワークフローのジョブだけ（ADR-0042） |
| `deploy.yml`             | `main` への push            | D1 のマイグレーションを適用し、`wrangler deploy`             |
| `analyze.yml`            | 毎朝・`workflow_dispatch`   | 解析（4.5）                                                  |
| `mutation-weekly.yml`    | 毎週月曜 4:00 JST・手動     | Stryker と mutmut の全体実行。80% 未満なら Issue を立てる     |

### 7.2 PR の検査

| 技術           | 整形                  | Lint・静的解析                                                         | 型                          | テスト・ゲート                                         |
| -------------- | --------------------- | ---------------------------------------------------------------------- | --------------------------- | ------------------------------------------------------ |
| Python         | `ruff format --check` | `ruff check`（`select = ["ALL"]`、除外は理由付きで設定ファイルに書く） | pyright `strict`            | pytest、カバレッジ 80%（行・分岐）、mutmut（変更したモジュール） |
| TypeScript     | Biome（format）       | ESLint（typescript-eslint `strictTypeChecked`・`stylisticTypeChecked`、react-hooks、jsx-a11y） | `tsc --noEmit`（`strict`、`noUncheckedIndexedAccess`、`exactOptionalPropertyTypes`） | Vitest、カバレッジ 80%（行・分岐・関数・文）、Stryker（変更したファイル、`break: 80`） |
| SQL（D1）      | ―                     | ―                                                                      | ―                           | マイグレーションを Vitest の D1 に適用して検証          |
| 画面           | ―                     | ―                                                                      | ―                           | Playwright の E2E と Acceptance Test、axe               |
| Markdown       | ―                     | markdownlint-cli2                                                      | ―                           | ―                                                      |
| ワークフロー   | ―                     | actionlint、zizmor                                                     | ―                           | action の SHA 固定を検査                               |
| リポジトリ全体 | ―                     | gitleaks                                                               | ―                           | Acceptance Test の無改変検査（merge base から、ADR-0067・0073） |

- カバレッジの閾値は `pull_request` でだけ強制する（ADR-0065）。
- 抑制コメント（`# noqa`、`eslint-disable`、`@ts-expect-error`、`# pyright: ignore`）は、理由を同じ行に書いたものだけを許し、Lint で検査する。
- Stryker の PR 実行は、merge base から変更した `web/**/src` のファイルだけを `--mutate` に渡す。対象が無ければ成功とする。
- mutmut の PR 実行で、変更したモジュールだけに絞る方法は開発基盤の Issue で確かめる。絞れない場合は全体を実行する。

### 7.3 テストのサイズ

ADR-0004 に従う。

| サイズ | 範囲                                                          | 例                                         |
| ------ | ------------------------------------------------------------- | ------------------------------------------ |
| small  | 1 プロセス、I/O なし                                          | 本文の抽出、語の判定、集計、色と大きさの計算 |
| medium | ローカルの依存（Sudachi の辞書、Miniflare の D1、スタブの HTTP） | Sudachi の解析、Worker の API、取得のリトライ |
| large  | ブラウザ（Playwright）                                       | 閲覧画面と管理サイトの E2E、Acceptance Test |

## 8. デプロイ

- `main` へのマージで `deploy.yml` が動き、`wrangler d1 migrations apply --remote` の後に `wrangler deploy` を行う。
- Cloudflare の API トークン（Workers Scripts: Edit、D1: Edit）とアカウント ID は GitHub Secrets に置く。
- Worker の secret（`ANALYSIS_INGEST_TOKEN`、`GITHUB_DISPATCH_TOKEN`、`ACCESS_TEAM_DOMAIN`、`ACCESS_AUD`）はオーナーが `wrangler secret put` で登録する。
- Access のアプリケーションと D1 のデータベースの作成は、オーナーの作業である。

## 9. 未決事項と確かめること

| 事項                                     | 扱い                                           |
| ---------------------------------------- | ---------------------------------------------- |
| SudachiDict V1 のユーザー辞書 CSV の列   | 解析の Issue で確かめ、テストのフィクスチャに残す |
| Qiita・Zenn の HTML のセレクタ           | 取得と抽出の Issue で確かめる                   |
| mutmut を変更したモジュールに絞る方法    | 開発基盤の Issue で確かめる                     |
| YouTube Data API の 1 日のアップロード上限 | AI 設定（定期実行）の側で確かめる。上限に当たった日は PR に理由を書いて進める |
