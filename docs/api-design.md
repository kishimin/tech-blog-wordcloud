# API 設計

Worker（Hono）が提供する API の契約である。すべて JSON（`application/json; charset=utf-8`）で、日時は ISO 8601 の UTC で返す。

## 共通

### エラーの形

```json
{ "error": { "code": "validation_failed", "message": "word must be 1 to 50 characters" } }
```

| HTTP | `code` | 使う場面 |
| --- | --- | --- |
| 400 | `validation_failed` | 入力が契約に合わない |
| 401 | `unauthorized` | 内部 API のトークンが無い・違う |
| 403 | `forbidden` | 管理用 API で Access の JWT を検証できない |
| 404 | `not_found` | 単位・語が無い |
| 409 | `conflict` | 同じ語がすでにある。解析の `runId` が存在しない、または実行中ではない |
| 500 | `internal_error` | 予期しない失敗。`message` に原因の詳細を入れない |

`message` に秘密情報、トークン、メールアドレスを入れない。

## 公開 API（`/api/public`）

誰でも呼べる。`Cache-Control: public, max-age=300` を付ける。

### `GET /api/public/units`

選べる単位の一覧を返す。順は、全記事、媒体（キーの順）、年（新しい順）、記事（公開日の新しい順）。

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
設定・除外語・ユーザー辞書を変える要求（`PUT`・`POST`・`DELETE`）が成功すると、Worker は同じ D1 の batch で `reason: settings` の解析の依頼
（`analysis_runs` の `queued`）を入れる。変更と依頼は両方入るか、どちらも入らない。応答には次を含める。

```json
{ "analysis": { "requested": true } }
```

依頼を入れた後、Worker は `analyze.yml` を起動してから応答する（`docs/design.md` 4.5）。起動できなくても応答は変えない。変更と依頼は入っていて、後の見回りが起動し直すためである。

- 403 は、`/api/admin` の下のすべてのパスとメソッドで、ほかの検査より先に返す。何も読まず、何も変えない。
- 400・404・409・500 を返したときは、変更も依頼も入らない。
- 応答には `Cache-Control: no-store` を付ける。
- 文字列は、NFKC で正規化して前後の空白を除いてから検査し、その形で保存する。文字数は Unicode のコードポイントで数える。
  「同じ語」「同じ表層形」も、この形の完全一致で決める（大文字と小文字は区別する）。
  大文字と小文字だけが違う表層形も別の登録として受け付けるが、解析の辞書では同じ見出しになる（`docs/design.md` 4.3）。
- 除外語、`surface`、`normalizedForm` は 1〜50 文字で、制御文字と、対にならないサロゲートを含まない。除外語と `surface` には `.` と `..` を使えない
  （URL のパスとして読み替えられ、削除の要求を送れないため）。
- `DELETE` のパスの語は URL エンコードし、保存されている形と完全に一致するものだけを消す。

### `GET /api/admin/settings` / `PUT /api/admin/settings`

```json
{ "qiitaUserId": "example", "zennUsername": "example", "includedPos": ["名詞", "動詞", "形容詞", "形状詞"] }
```

- `qiitaUserId`・`zennUsername`: 空文字は未設定。英数字・`_`・`-` だけ、1〜40 文字。
- `PUT` は 3 つの項目をすべて受け取り、まとめて置き換える。200 と上の `analysis` を返す。
- `includedPos`: 次の大分類から 1 つ以上。重複は 1 つにまとめ、次の順にそろえて保存し、返す。名詞、代名詞、形状詞、連体詞、副詞、接続詞、感動詞、動詞、形容詞、助動詞、助詞、接頭辞、接尾辞、記号、補助記号、空白。

### 除外語

| メソッド | パス | 本文・応答 |
| --- | --- | --- |
| GET | `/api/admin/excluded-words` | `{ "words": [{ "word": "こと", "createdAt": "..." }] }`（語の順） |
| POST | `/api/admin/excluded-words` | `{ "word": "こと" }` → 201 と `{ "analysis": { "requested": true } }`。同じ語があれば 409 |
| DELETE | `/api/admin/excluded-words/:word` | 200 と `{ "analysis": { "requested": true } }`。無ければ 404 |

### ユーザー辞書

| メソッド | パス | 本文・応答 |
| --- | --- | --- |
| GET | `/api/admin/user-dictionary` | `{ "entries": [Entry] }`（表層形の順） |
| POST | `/api/admin/user-dictionary` | `Entry` → 201 と `{ "analysis": { "requested": true } }`。同じ表層形があれば 409 |
| DELETE | `/api/admin/user-dictionary/:surface` | 200 と `{ "analysis": { "requested": true } }`。無ければ 404 |

```json
{ "surface": "Cloudflare Workers", "reading": "クラウドフレアワーカーズ", "normalizedForm": "Cloudflare Workers", "pos": "proper" }
```

- `surface`・`normalizedForm`: 1〜50 文字。`reading`: 全角のカタカナ（`ァ` U+30A1 〜 `ヺ` U+30FA。`ヴ`・`ヵ`・`ヶ` を含む）と長音符 `ー`（U+30FC）だけの 1〜100 文字。半角のカタカナは、上の正規化で全角になるので受け付ける。`pos`: `proper`（固有名詞）か `common`（普通名詞）。

### 解析の起動と状態

| メソッド | パス | 内容 |
| --- | --- | --- |
| POST | `/api/admin/analysis` | 「今すぐ更新」。`reason: manual` の依頼を入れ、202 と `{ "analysis": { "requested": true } }` |
| GET | `/api/admin/analysis` | 直近 10 件の依頼と実行の状態を、`requestedAt` の新しい順（同じなら後に入った順）に D1 から返す |

```json
{
  "runs": [
    { "reason": "manual", "requestedAt": "...", "status": "in_progress", "url": "https://github.com/..." }
  ]
}
```

待機中・実行中の依頼があるときも `POST` は 202 を返す。依頼は `queued` として加わり、次の確認で 1 回の解析にまとめられる（FR-28）。
画面がボタンを押せなくするのは、二重に押すのを防ぐためである。

`status` は `queued`・`in_progress`・`success`・`failure`。`url` は Actions が報告した実行の URL で、まだ無ければ `null`。

## 内部 API（`/api/internal`）

GitHub Actions の `analyze.yml` だけが呼ぶ。`Authorization: Bearer <OIDC トークン>` を `docs/design.md` 6 章の規則で検証する。
違えば 401。Actions は `id-token: write` の権限で、audience `tech-blog-wordcloud` のトークンを取得して送る。

### `POST /api/internal/analysis-runs/claim`

いま解析するかを尋ねる（`docs/design.md` 4.5）。本文は `{ "githubRunUrl": "https://github.com/.../actions/runs/123" }`。

- 解析するとき: 200 と `{ "runId": 12, "reasons": ["manual", "settings"] }`。`queued` の依頼をすべて `in_progress` にし、`githubRunUrl` を記録する
- 解析しないとき: 204。前の解析が `in_progress` のあいだ（30 分以内）も 204
- `githubRunUrl` が無い、または `https://` で始まる文字列ではない、本文が JSON として読めないときは 400 で、何も変えない
- `runId` を `finish` で終えるまでに入った依頼は、終えた後の `claim` で渡す

### `POST /api/internal/analysis-runs/:runId/finish`

`{ "status": "success" }` または `{ "status": "failure" }`。そのとき `in_progress` にした依頼をすべてその状態にする。204。
存在しない、またはすでに終わった `runId`（数として読めないものを含む）は 409。`status` が上の 2 つ以外、または本文が JSON として読めないときは 400。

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

`qiitaUserId`・`zennUsername` は、未設定なら空文字 `""` で返す（管理用 API と同じ）。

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

- `failedSources` に入った媒体の記事と、その媒体の記事だけから成る単位は、前回の結果を残す。それ以外は本文の内容に置き換え、
  本文に含まれないものを消す。全記事と年には、取得できた媒体の記事だけで集計したものを送る（`docs/design.md` 3.3）。
- 次のどれかに当たる本文は 400 で、何も変えない。
  - 本文が 10 MB（10 × 1024 × 1024 バイト）を超える、UTF-8 として読めない、または JSON として読めない。長さは `Content-Length` を信じず、読んだバイト数で数える
  - 例に示した項目のどれかが欠けている、または型が違う（`failedSources`・`articles`・`units`・`words` は空の配列でもよい）
  - `words` が 1 つの単位で 300 語を超える
  - `source`・`failedSources` が `qiita`・`zenn` 以外、`type` が `docs/design.md` 3.2 の種類以外、`key` がその種類の形に合わない
  - 件数と頻度が 0 以上の整数ではない、日時が ISO 8601 の UTC ではない、`url` が `https://` で始まらない
  - 同じ記事、または同じ単位が 2 回出てくる
  - `failedSources` の媒体の記事、またはその媒体・その媒体の記事の単位が含まれる
- `runId` が存在しない、または `in_progress` ではないときは 409 で、何も変えない。30 分で打ち切られた解析が、後の結果を上書きしないためである。
- 日時は UTC のミリ秒つき ISO 8601（`2025-04-01T00:00:00.000Z`）にそろえて保存し、返す。
- 成功は 204。
