# API 設計

Worker（Hono）が提供する API の契約である。すべて JSON（`application/json; charset=utf-8`）で、日時は ISO 8601 の UTC で返す。

## 共通

### エラーの形

```json
{ "error": { "code": "validation_failed", "message": "word must be 1 to 50 characters" } }
```

| HTTP | `code`               | 使う場面                               |
| ---- | -------------------- | -------------------------------------- |
| 400  | `validation_failed`  | 入力が契約に合わない                   |
| 401  | `unauthorized`       | 内部 API のトークンが無い・違う        |
| 403  | `forbidden`          | 管理用 API で Access の JWT を検証できない |
| 404  | `not_found`          | 単位・語が無い                         |
| 409  | `conflict`           | 同じ語がすでにある                     |

`message` に秘密情報、トークン、メールアドレスを入れない。

## 公開 API（`/api/public`）

誰でも呼べる。`Cache-Control: public, max-age=300` を付ける。

### `GET /api/public/units`

選べる単位の一覧を返す。記事は公開日の新しい順。

```json
{
  "analyzedAt": "2026-12-17T21:03:12Z",
  "units": [
    { "type": "all", "key": "all", "label": "全記事", "articleCount": 42 },
    { "type": "source", "key": "qiita", "label": "Qiita", "articleCount": 30 },
    { "type": "year", "key": "2025", "label": "2025年", "articleCount": 18 },
    { "type": "article", "key": "zenn:example-slug", "label": "記事のタイトル", "articleCount": 1,
      "url": "https://zenn.dev/...", "publishedAt": "2025-04-01T00:00:00Z" }
  ]
}
```

解析の結果が 1 つも無いときは `units` が空の配列で、`analyzedAt` は `null`。

### `GET /api/public/units/:type/:key`

1 つの単位の語と統計を返す。`key` は URL エンコードする（`zenn:slug` の `:` を含む）。

```json
{
  "type": "all",
  "key": "all",
  "label": "全記事",
  "stats": { "articleCount": 42, "totalTokens": 51234, "distinctTokens": 6120 },
  "analyzedAt": "2026-12-17T21:03:12Z",
  "words": [["Cloudflare", 120], ["テスト", 98]]
}
```

`words` は最大 300 語で、`docs/design.md` 3.2 の順に並ぶ。単位が無ければ 404。

## 管理用 API（`/api/admin`）

Cloudflare Access の後ろにあり、Worker も `Cf-Access-Jwt-Assertion` を検証する。検証できなければ 403。
変更を伴う要求（`PUT`・`POST`・`DELETE`）が成功すると、Worker は同じ D1 の batch で `reason: settings` の解析の依頼
（`analysis_runs` の `queued`）を入れる。変更と依頼は両方入るか、どちらも入らない。応答には次を含める。

```json
{ "analysis": { "requested": true } }
```

依頼は `analyze.yml` の 5 分ごとの確認で拾われる（`docs/design.md` 4.5）。Worker は GitHub を呼ばない。

### `GET /api/admin/settings` / `PUT /api/admin/settings`

```json
{ "qiitaUserId": "example", "zennUsername": "example", "includedPos": ["名詞", "動詞", "形容詞", "形状詞"] }
```

- `qiitaUserId`・`zennUsername`: 空文字は未設定。英数字・`_`・`-` だけ、1〜40 文字。
- `includedPos`: 次の大分類から 1 つ以上。名詞、代名詞、形状詞、連体詞、副詞、接続詞、感動詞、動詞、形容詞、助動詞、助詞、接頭辞、接尾辞、記号、補助記号、空白。

### 除外語

| メソッド | パス                              | 本文・応答                                   |
| -------- | --------------------------------- | -------------------------------------------- |
| GET      | `/api/admin/excluded-words`       | `{ "words": [{ "word": "こと", "createdAt": "..." }] }`（語の順） |
| POST     | `/api/admin/excluded-words`       | `{ "word": "こと" }` → 201。同じ語があれば 409 |
| DELETE   | `/api/admin/excluded-words/:word` | 204。無ければ 404                            |

### ユーザー辞書

| メソッド | パス                                  | 本文・応答                                     |
| -------- | ------------------------------------- | ---------------------------------------------- |
| GET      | `/api/admin/user-dictionary`          | `{ "entries": [Entry] }`（表層形の順）          |
| POST     | `/api/admin/user-dictionary`          | `Entry` → 201。同じ表層形があれば 409           |
| DELETE   | `/api/admin/user-dictionary/:surface` | 204。無ければ 404                              |

```json
{ "surface": "Cloudflare Workers", "reading": "クラウドフレアワーカーズ", "normalizedForm": "Cloudflare Workers", "pos": "proper" }
```

- `surface`・`normalizedForm`: 1〜50 文字。`reading`: カタカナ 1〜100 文字。`pos`: `proper`（固有名詞）か `common`（普通名詞）。

### 解析の起動と状態

| メソッド | パス                     | 内容                                                                   |
| -------- | ------------------------ | ---------------------------------------------------------------------- |
| POST     | `/api/admin/analysis`    | 「今すぐ更新」。`reason: manual` の依頼を入れ、202 と `{ "analysis": { "requested": true } }` |
| GET      | `/api/admin/analysis`    | 直近 10 件の依頼と実行の状態を D1 から返す                               |

```json
{
  "runs": [
    { "reason": "manual", "requestedAt": "...", "status": "in_progress", "url": "https://github.com/..." }
  ]
}
```

`status` は `queued`・`in_progress`・`success`・`failure`。`url` は Actions が報告した実行の URL で、まだ無ければ `null`。

## 内部 API（`/api/internal`）

GitHub Actions の `analyze.yml` だけが呼ぶ。`Authorization: Bearer <OIDC トークン>` を `docs/design.md` 6 章の規則で検証する。
違えば 401。Actions は `id-token: write` の権限で、audience `tech-blog-wordcloud` のトークンを取得して送る。

### `POST /api/internal/analysis-runs/claim`

いま解析するかを尋ねる（`docs/design.md` 4.5）。本文は `{ "githubRunUrl": "https://github.com/.../actions/runs/123" }`。

- 解析するとき: 200 と `{ "runId": 12, "reasons": ["manual", "settings"] }`。`queued` の依頼をすべて `in_progress` にし、`githubRunUrl` を記録する
- 解析しないとき: 204

### `POST /api/internal/analysis-runs/:runId/finish`

`{ "status": "success" }` または `{ "status": "failure" }`。そのとき `in_progress` にした依頼をすべてその状態にする。204。
存在しない、またはすでに終わった `runId` は 409。

### `GET /api/internal/analysis-config`

```json
{
  "qiitaUserId": "example",
  "zennUsername": "example",
  "includedPos": ["名詞", "動詞", "形容詞", "形状詞"],
  "excludedWords": ["こと"],
  "userDictionary": [Entry]
}
```

### `PUT /api/internal/results`

解析の結果をまとめて置き換える（`docs/design.md` 3.3）。

```json
{
  "runId": 12,
  "analyzedAt": "2026-12-17T21:03:12Z",
  "failedSources": ["zenn"],
  "articles": [{ "source": "qiita", "sourceId": "abc", "title": "...", "url": "...", "publishedAt": "..." }],
  "units": [{ "type": "all", "key": "all", "label": "全記事",
              "stats": { "articleCount": 1, "totalTokens": 10, "distinctTokens": 8 },
              "words": [["語", 3]] }]
}
```

- `failedSources` に入った媒体の記事と単位は、前回の結果を残す。それ以外は、本文に含まれないものを消す。
- 本文は 10 MB まで。`words` は単位ごとに 300 語まで。違反は 400 で、何も変えない。
- 成功は 204。
