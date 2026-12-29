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
                      │  └ /api/internal/*  Actions だけ（GitHub の OIDC）            │
                      │ D1: 設定・記事のメタデータ・集計結果・解析の依頼              │
                      └──────────────────────────────────────────▲───────────────────┘
                                                                  │ 定期: 依頼の確認
                                                                  │ 依頼があれば: 設定の取得・結果の登録
                      ┌──────────── GitHub Actions: analyze.yml ──┴──┐
                      │ 0. 依頼を確認（無ければ終わる）              │
                      │ 1. 設定を取得  2. Qiita・Zenn から記事を取得 │
                      │ 3. 本文を抽出  4. Sudachi で解析・集計       │
                      │ 5. 結果を登録                                │
                      └──────────────────────────────────────────────┘
 GitHub main ── push ──▶ Cloudflare Workers Builds ──▶ D1 のマイグレーション、Worker のデプロイ
```

Sudachi は Worker の中では動かさない。辞書が数十 MB あり、Worker のサイズ上限を超えるためである。
解析は GitHub Actions で行い、ワードクラウドはブラウザが頻度から描く。Worker は設定と頻度を配るだけにする。

運用に API トークンや共有の秘密を使わない（NFR-3）。例外は、Worker が GitHub の解析を起動するためのトークン 1 つである（4.5）。
Actions から Worker への認証は GitHub の OIDC トークンで行い、デプロイは GitHub と連携した Workers Builds が行う。
ほかにトークンを置かないので、漏れる・失効する・入れ忘れる、が起きるのはこの 1 つだけで、失効しても解析の起動が遅くなるだけで済む。

### 1.1 ディレクトリ

```text
analysis/            Python。記事の取得、本文の抽出、Sudachi の解析、集計、結果の登録
  src/tech_blog_wordcloud/
  tests/             small・medium
web/                 TypeScript。Bun のワークスペース
  worker/            Hono の Worker。API と Static Assets の配信
  app/               React。閲覧画面と管理サイト（Vite でビルドし、Static Assets にする）
  migrations/        D1 のマイグレーション（SQL）
acceptance/          Acceptance Test（Playwright、Vitest、pytest）。確定後は編集しない
docs/                要件定義書と設計書
.github/workflows/   CI・解析・ミューテーション
```

## 2. 技術スタック

| 領域 | 技術 |
| --- | --- |
| 解析 | Python 3.13、uv、SudachiPy 0.7 系、SudachiDict-core（V1 形式）、httpx、selectolax（HTML） |
| Worker | TypeScript、Hono、Cloudflare Workers、D1、Bun（パッケージ管理とスクリプト） |
| 画面 | React、Vite、wordcloud2.js、Noto Sans JP（Web フォント） |
| テスト | pytest、Vitest（Worker の D1 は Node から Miniflare で動かす。7.3）、Playwright、axe |
| ミューテーション | StrykerJS（Vitest ランナー）、mutmut（Python） |

ライブラリの版は lockfile（`uv.lock`、`bun.lock`）で固定し、CI は lockfile を変えずに入れる（`uv sync --locked`、`bun install --frozen-lockfile`）。

## 3. データ

### 3.1 D1 のテーブル

| テーブル | 主な列 | 内容 |
| --- | --- | --- |
| `settings` | `qiita_user_id`、`zenn_username`、`updated_at` | 1 行だけ |
| `included_pos` | `pos` | 数える品詞の大分類 |
| `excluded_words` | `word`、`created_at` | 除外語（正規化形か、記事での表記） |
| `user_dictionary` | `surface`、`reading`、`normalized_form`、`pos`（`proper`・`common`）、`created_at` | ユーザー辞書 |
| `articles` | `id`、`source`（`qiita`・`zenn`）、`source_id`、`title`、`url`、`published_at` | 記事のメタデータ。本文は保存しない |
| `clouds` | `unit_type`、`unit_key`、`label`、`article_count`、`total_tokens`、`distinct_tokens`、`words`（JSON）、`analyzed_at` | 単位ごとの集計結果 |
| `analysis_runs` | `id`、`reason`（`schedule`・`manual`・`settings`）、`status`（`queued`・`in_progress`・`success`・`failure`）、`requested_at`、`started_at`、`finished_at`、`github_run_url`、`run_id` | 解析の依頼と実行の記録。`run_id` は 1 回の解析にまとめた依頼に共通の番号で、`queued` のあいだは `NULL` |

`included_pos` の初期値は マイグレーションで 名詞・動詞・形容詞・形状詞 の 4 行を入れる。

本番の D1 は作成済みである（2026-12-17、リージョン APAC）。ID は秘密情報ではないので `wrangler.jsonc` に書く。

| 項目 | 値 |
| --- | --- |
| `database_name` | `tech-blog-wordcloud` |
| `database_id` | `046bf05c-7c82-4832-913c-d58eafc12023` |
| `binding` | `DB` |

### 3.2 単位の識別子

| 種類 | `unit_type` | `unit_key` | 表示名の例 |
| --- | --- | --- | --- |
| 全記事 | `all` | `all` | 全記事 |
| 媒体 | `source` | `qiita`・`zenn` | Qiita |
| 年 | `year` | `2025` など | 2025年 |
| 記事 | `article` | `qiita:<id>`・`zenn:<slug>` | 記事のタイトル |

記事が 1 件も無い媒体と年の単位は作らない。年は、記事の公開日時を日本時間に換算してから取る（UTC で 12 月 31 日 15:00 以降の記事は翌年に入る）。

`words` は `[["語", 頻度], ...]` の配列で、頻度の降順、同じ頻度なら語の Unicode のコードポイント順に並べ、上位 300 語までにする。

### 3.3 結果の置き換え

解析の結果は、1 回の登録で `articles` と `clouds` をまとめて置き換える（D1 の batch で 1 つのトランザクションにする）。
途中で失敗したときは前回の結果が残る。
D1 は 1 回の呼び出しで束縛できる値が 100 個まで、1 行・1 つの値が 2 MB まで、無料枠では 1 回の Worker の呼び出しで 50 クエリまでである
（[D1 の制限](https://developers.cloudflare.com/d1/platform/limits/)。`batch` は 1 クエリと数える）。
記事 300 本で単位は約 310 あるため、行は約 1 MB ごとの JSON にまとめて 1 つの束縛値で渡し、SQL の `json_each` で行へ戻す。
置き換えの各文は、`run_id` の依頼がまだ `in_progress` であることを同じトランザクションの中で確かめてから書く。
確かめた結果が偽なら何も変わらず、API は 409 を返す。取得に失敗した媒体があれば、その媒体の記事と、その媒体の記事だけから成る単位（その媒体、その記事、その媒体の記事しか無い年）は前回のものを残す（FR-4）。
それ以外の単位（全記事、取得できた媒体の記事がある年など）は、取得できた媒体の記事だけで集計して置き換える（2026-12-19 オーナー決定、#5）。
その日は失敗した媒体の分が抜け、次に両方の取得が成功すると戻る。取得できた媒体に記事が 1 本も無ければ、全記事の単位は作られず、
戻るまで無くなる。

取得しようとした媒体がすべて失敗したときは、結果を登録せず、解析を失敗として終える。

## 4. 解析の処理

### 4.1 取得

アカウントが未設定の媒体には要求を送らない（FR-3）。失敗ではないので `failedSources` に入れず、その媒体の前回の結果は消える。
両方とも未設定なら、取得・解析・登録をせず、前回の結果を残したまま、依頼を成功として終える。

| 媒体 | 一覧 | 本文 |
| --- | --- | --- |
| Qiita | `GET https://qiita.com/api/v2/users/<id>/items?page=<n>&per_page=100` | 一覧の `rendered_body`（HTML） |
| Zenn | `GET https://zenn.dev/api/articles?username=<name>&order=latest&page=<n>` | `GET https://zenn.dev/api/articles/<slug>` の `article.body_html` |

- Qiita はトークン無しで 1 時間に 60 回まで要求できる（応答ヘッダー `rate-limit` で確認した）。100 件ずつ取るので、記事 300 本でも 3 回で済む。
  1 ページの件数が 100 件に満たなくなるまでたどる。`private: true` の記事は除く。
- Zenn の一覧は `next_page` が `null` になるまでたどる。`zenn.dev/api` は公式に公開された API ではないため、
  応答の形が想定と違うときは Zenn の取得を失敗として扱い、Qiita だけで続ける。
  Qiita も同じく、接続できない・200 以外・想定と違う形のどれかなら Qiita の取得を失敗として扱う。
  想定する形は次のとおりで、本文が JSON として読めない、使う項目が欠けている、型が違う、日時が読めない、のどれかなら
  「想定と違う形」である。ほかの項目は見ない。
  - Qiita の一覧: オブジェクトの配列。`id`・`title`・`url`・`created_at`・`rendered_body` はどれも文字列、`private` は真偽値
  - Zenn の一覧: オブジェクト。`articles` はオブジェクトの配列で、`slug`・`title`・`path`・`published_at` はどれも文字列。`next_page` は整数か `null`
  - Zenn の本文: オブジェクト。`article` はオブジェクトで、その `body_html` は文字列
  - 日時（`created_at`・`published_at`）はタイムゾーン付きの ISO 8601
- 途中のページや 1 本の本文だけが失敗したときも、その媒体の全体を失敗とし、記事を 1 件も返さない。
- どちらも、1 件の要求は応答の最後まで含めて 30 秒で打ち切る。要求の間隔は 1 秒以上空ける。
  User-Agent は `tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)` とする。
- 一覧はどちらも `page=1` から始める。一覧をたどるあいだに記事が増えると、同じ記事（Qiita の `id`、Zenn の `slug` が同じもの）が
  次のページにもう一度出る。最初の 1 件だけを使う。
- Zenn の `next_page` が今のページより大きくない、または `articles` が空なのに `next_page` が `null` ではないときは、
  終わらない繰り返しになりうるので、想定と違う形として扱う。
- Qiita の「100 件に満たない」は、`private: true` を除く前の件数で数える。除いた後で数えると、非公開の記事が混じるページで早く止まるためである。Zenn の `next_page` のキーが無いときも、想定と違う形として扱う。使う項目の形は `private: true` の記事でも確かめる。
- 転送（3xx）はたどらず、200 以外として扱う。
- 取得の失敗として扱うのは、ここに挙げた種類（`httpx` の通信エラー、30 秒の超過、200 以外、想定と違う形）だけである。それ以外の例外はプログラムの誤りなので、握りつぶさず呼び出し元へ伝える（媒体どうしを並行して取得するため、`ExceptionGroup` に包まれうる）。
- 媒体が失敗したときは、媒体名・理由・要求先の URL（クエリを含む）を 1 件、`tech_blog_wordcloud.articles` の WARNING で記録する。応答の本文とヘッダーは記録しない。`Fetched` と例外の契約は変えない。
- 間隔は要求の開始から次の要求の開始までで測る。時間がかかるのは Zenn の本文で、300 本なら約 5 分である。
  残りの約 5 分を依存の導入・解析・登録に充て、解析全体を 10 分以内に収める（NFR-6）。媒体どうしは並行して取得する。

取得の入口は `tech_blog_wordcloud.articles` の次の関数である。

```python
async def fetch_articles(accounts: Accounts, *, transport: httpx.AsyncBaseTransport | None = None) -> Fetched
```

- `Accounts(qiita_user_id: str, zenn_username: str)`。空文字は未設定である。
- `Fetched(articles: tuple[Article, ...], failed_sources: tuple[str, ...])`。`failed_sources` は `qiita`・`zenn` の順に並べる。
- `Article(source, source_id, title, url, published_at, html)`。`source` は `qiita` か `zenn`、`source_id` は Qiita の `id` か Zenn の `slug`、`published_at` はタイムゾーン付きの `datetime`、
  `html` は媒体が返した本文である。Zenn の `url` は一覧の `path` の前に `https://zenn.dev` を付ける。公開日時は Qiita の `created_at`、Zenn の `published_at` を使う。
- テストは `transport` を差し替え、媒体へ接続しない。待ち時間と期限は asyncio のイベントループの時計だけで測るので、
  テストは時計の進むループを使い、実際には待たずに 30 秒と 1 秒を確かめる。時間を変える設定は作らない。

### 4.2 本文の抽出

解析する文章は、記事のタイトルと、本文の HTML から取り出した文章である（FR-5）。タイトルも 4.3 の同じ判定で数える。

入口は `tech_blog_wordcloud.text` の `extract_text(article: Article) -> str` である。1 行目をタイトルとする。

HTML から次の要素を取り除いてから、文字列を取り出す。要素ごとに改行で区切り、語が要素をまたいでつながらないようにする。
ブロックの要素だけでなく、`strong` や `a` などインラインの要素の前後でも区切る。画像の説明（`figcaption`）は文章なので残す。

| 除くもの | Qiita（`rendered_body`） | Zenn（`body_html`） |
| --- | --- | --- |
| コードブロック（言語名・ファイル名を含む） | `pre`、`div.code-frame` | `pre`、`div.code-block-container` |
| インラインコード | `code` | `code` |
| 数式 | `div.code-frame`（言語が `math`）、文字列の `$…$`・`$$…$$` | `embed-katex` |
| 画像 | `img`、`figure` の画像 | `img`、`figure` の画像 |
| 埋め込み | `iframe`、`script`、`blockquote.twitter-tweet` | `iframe`、`script`、`.embed-block` |
| URL | テキスト中の `http://`・`https://` で始まる文字列 | 同じ |

セレクタは、2026-12-19 に両媒体の公式の記法ガイド（Qiita の「Markdown記法 チートシート」、Zenn の「ZennのMarkdown記法一覧」）の HTML で確かめた。
テストのフィクスチャは、同じ形に創作した文章を入れて作る。

- Qiita のインラインの数式には印となる要素が無く、`$…$` の文字のまま返る（`<span>` に入ることも、段落にそのまま入ることもある）。
  `$$…$$` は中身が空でなければ数式とみなす。`$…$` は、開く `$` の直後と閉じる `$` の直前が空白ではなく、
  閉じる `$` の直後が数字ではないものだけを数式とみなす。
  「$100 と $200」のような金額を消さないためである。Zenn は数式を必ず `embed-katex` にするので、`$` を数式とみなさない。
- Qiita は段落の中の改行を `<br>` で返す。`$$…$$` だけは、同じ段落の中の `<br>` をまたいで数式とみなす。段落などほかの要素はまたがない（離れた `$$` の間の文章を消さないため）。`$…$` は 1 行の中だけである。
- URL は、`http://`・`https://` から、空白か ASCII 以外の文字の手前までとする。`https://example.com を参照` も `https://example.comを参照` も「を参照」が残る。
- Zenn の埋め込みは、`span.embed-block` の後ろに URL を文字列とする非表示の `<a>` を伴う。これは URL として除く。
- 文字列の中の空白（改行を含む）は 1 つの半角空白にまとめ、タイトルの 1 行目も同じにする。URL と数式を除いた跡は、要素と同じく行の区切りになる（前後の語はつながらない）。数字は ASCII の `0`〜`9` である。

### 4.3 形態素解析

- SudachiPy の分割モード C。システム辞書は SudachiDict-core。
- ユーザー辞書は、D1 の `user_dictionary` から CSV を作り、SudachiPy のユーザー辞書のビルド機能でバイナリにして読み込む。
  CSV は SudachiDict の [V1 形式](https://github.com/WorksApplications/Sudachi/blob/develop/docs/user_dict_v1.md)にする
  （2026-12-19 に SudachiPy 0.7.0 と SudachiDict-core 20261015 で確かめた）。
  - 1 行目にヘッダーを置く。列は `IndexForm,LeftId,RightId,Cost,Headword,POS1,POS2,POS3,POS4,POS5,POS6,ReadingForm,NormalizedForm,DictionaryForm,SplitA,SplitB,WordStructure,UserData`。
  - 品詞は `名詞,固有名詞,一般,*,*,*`（`proper`、連接 ID 4786）か `名詞,普通名詞,一般,*,*,*`（`common`、連接 ID 5146）。コストは自動推定の `-32768` とする。
  - `IndexForm` は表層形を SudachiPy の `TextNormalizer` に通した形にする。Sudachi は文章を正規化してから辞書を引くので、
    通さないと大文字や全角を含む語が一致しない。そのため、大文字と小文字、全角と半角は区別しない。
  - 数えるときの語は、登録した `normalizedForm` そのものである。CSV の `NormalizedForm` はカンマを含むと別の語への参照と解釈され、
    ビルドが失敗する。そのため `NormalizedForm` は空にし、`UserData` に入れた値を `Morpheme.user_data()` で読む。
  - Sudachi は CSV のどの列でも `\uXXXX` を文字に読み替える。登録した文字列のまま扱うため、`\` は `\u005c` と書く。
  - 語が 0 件の CSV はビルドできない。登録が無いときはユーザー辞書を作らない。
- Sudachi が 1 度に受け取る文章は 49,149 バイトまでである。抽出した文章の行ごとに渡し、それより長い行は分けて渡す。
- 語の判定:
  1. 品詞の大分類（`part_of_speech()[0]`）が `included_pos` に含まれる
  2. 正規化形（`normalized_form()`）も、下に定める表記も `excluded_words` に含まれない。文字列の完全一致で比べ、除外語の側は変換しない。
     画面に出るのは表記なので、正規化形だけで比べると、画面で見えている語を登録しても除けない
  3. 正規化形が空白だけ、記号だけ、数字だけ、ひらがな 1 文字ではない。空白・記号・数字だけの語とは、文字（Unicode の分類が L で、
     `ー` や `々` の Lm を除くもの）を 1 つも含まない語である。`1.2` のような組み合わせも含む。
     ユーザー辞書の語も、登録した `normalizedForm` で同じ判定をする。文字を含まない形（例: `1.1.1.1`）で登録した語は数えない
- 数えるのは正規化形である。画面に出すのは、記事で使った表記である（4.4、#28）。正規化形は「為る」「居る」のように、記事に無い形になることがある。
- 語の表記は次のとおり決める。
  - Sudachi の辞書形（`dictionary_form()`）を使う。活用した語は「走った」なら「走る」になる。
  - 辞書形は英字の大文字と小文字を変える（`Playwright` が `playwright`、`The` が `THE`）。大文字と小文字だけが表層形と違うときは、表層形を使う。
  - 「感じた」の辞書形は「感ずる」になる。辞書形が「〜ずる」で正規化形が同じ語幹の「〜じる」なら、正規化形を使う。
  - どちらも NFKC でそろえる（全角の英数字と半角のカタカナ）。
  - 文字を含まないか、ひらがな 1 文字になる表記（例: 「パーミル」と数える「‰」）は使わず、正規化形を表記とする。
  - ユーザー辞書の語の表記は、登録した `normalizedForm` そのものである。

### 4.4 集計

各記事の語の頻度を数え、単位ごとに足し合わせる。統計は次のとおり。

| 統計 | 定義 |
| --- | --- |
| 記事数 | 単位に含まれる記事の数 |
| 延べ語数 | 4.3 の判定を通った語の延べ数 |
| 異なり語数 | 4.3 の判定を通った語の種類の数 |
| 解析した日時 | 結果を登録した日時（UTC で保存し、画面は日本時間で表示） |

延べ語数と異なり語数は、上位 300 語に絞る前のすべての語で数える。どちらも正規化形で数え、表記には左右されない。

単位の語は、正規化形ごとに回数を合計し、その単位で一番多く使った表記 1 つで登録する。回数が同じなら正規化形と同じ表記、
それも無ければ文字コードの順で最初の表記とする。表記は単位ごとに選ぶので、記事の単位にはその記事の書き方が出る。

別々に数える語でも、選んだ表記が同じなら（「居る」と「要る」がどちらも「いる」など）、1 つの語として回数を足して登録する。
異なり語数は正規化形で数えるので、登録した語の数より多くなることがある。片方を正規化形で並べる案は採らない。
実際の記事では「いら（ない）」1 回のために、745 回の「いる」が「居る」と表示されたためである（2026-12-28 に確かめた）。

同じ記事と設定からは、解析した日時を除いて同じ結果を登録する。記事が返ってきた順にも左右されないよう、
登録する記事と単位の順を、単位は 全記事・媒体・年・記事、その中はキーの順に決めておく（記事は `source`・`source_id` の順）。

### 4.5 起動

`analyze.yml` は、Worker からの起動（`workflow_dispatch`）、予備の 5 分ごとの設定（`schedule: cron: "*/5 * * * *"`）、手動で起動し、
最初に `POST /api/internal/analysis-runs/claim` で「いま解析するか」を Worker に尋ねる。Worker は次のどちらかなら依頼を 1 つ渡す。

| きっかけ | Worker の判断 |
| --- | --- |
| 今すぐ更新・設定の保存 | 管理用 API が `analysis_runs` に `queued` の依頼を入れている |
| 毎朝 6:00 JST | 現在時刻が今日の 6:00 JST 以降で、かつ今日の 6:00 JST 以降に `schedule` の解析がまだ無い。0:00〜6:00 JST の確認では作らない（Worker が `reason: schedule` の依頼を作って渡す） |

- 渡すときに、その時点の `queued` の依頼をすべて `in_progress` にまとめる。解析中に来た依頼は `queued` のまま残り、次の確認で拾われる（FR-28）。
- 渡した依頼の `run_id` は、まとめた依頼の `id` のうち最小のものにする。これが API の `runId` である。
- `in_progress` の依頼が 30 分を超えて終わっていなければ、失敗として扱い、新しい依頼を渡せるようにする（ランナーが途中で消えた場合）。
  30 分は `started_at`（`in_progress` にした日時）から測る。失敗にした後は上の表の判断に戻り、`queued` の依頼も定期の条件も無ければ渡さない。
- 定期の解析があるかは、`reason` が `schedule` の行の `requested_at`（依頼を作った日時）で判断する。状態は問わない。
- 定期の解析は 1 日に 1 回だけ作る。失敗しても、その日はもう作らない（5 分ごとに失敗を繰り返さないため）。次は翌朝か「今すぐ更新」で解析する。
- 依頼が無ければ、ワークフローは解析の手順を飛ばして数秒で終わる。公開リポジトリなので Actions の時間は無料である。
- `concurrency` を 1 つのグループにし、`cancel-in-progress: false` とする。実行中の解析を取り消さない。
- GitHub の `schedule` は、5 分ごとに設定しても遅れたり飛ばされたりする。2026-12-26 からの 24 時間の実測では数時間に 1 回だった（#26）。
  2026-12-28 にも、登録したユーザー辞書が 30 分以上待たされた。そこで、起動は Worker が行い、GitHub の `schedule` はトークンが切れたときの予備として残す（#36）。
- Worker が起動するのは次のときである。どちらも `POST https://api.github.com/repos/kishimin/tech-blog-wordcloud/actions/workflows/analyze.yml/dispatches` を `main` に対して呼ぶ。
  - 管理用 API の変更か「今すぐ更新」が成功した直後。続けて変更すると起動も続くが、`concurrency` で待つ実行は 1 つだけになり、最後の実行が残りの依頼をまとめて拾う。
  - Cloudflare の Cron Trigger による 10 分ごとの見回りで、待っている依頼か、まだ行っていない朝の解析があり、解析中でないとき。10 分ごとなので 6:00 JST ちょうどにも動く。
- トークンは Worker の secret `GITHUB_DISPATCH_TOKEN` に置く。無ければ GitHub を呼ばないので、手元とテストでは何も起動しない。
- 起動の要求は 10 秒で打ち切り、転送はたどらない。失敗しても管理用 API の応答は変えず、ログには状態コードか例外の名前だけを出す。
- 手動で起動するとき: `gh workflow run analyze.yml -R kishimin/tech-blog-wordcloud`
- ワークフローが自分を起動し直して待ち続ける案は、トークンは要らないが、ランナーをほぼ一日中使うので採らない。

ワークフローの決まりは次のとおりである。

- `claim` の前に行うのは、リポジトリの取得とツールの用意だけである。依存の導入（`uv sync --locked`）は、依頼を受け取った後に行う。
- `claim` には、その実行の URL を `githubRunUrl` として送る。応答の `runId` を、解析のコマンド（4.6）と `finish` に渡す。
- `claim` が 200・204 以外を返したとき、または通信に失敗したときは、ジョブを失敗にする。依頼を受け取っていないので `finish` は送らない。
- 依頼を受け取った後のステップがすべて成功したら `success` を、1 つでも 0 以外で終わるか時間切れになったら `failure` を `finish` に送る。
  `failure` を送ったときと、`finish` の送信に失敗したときは、ジョブも失敗にする。残った `in_progress` は、上の 30 分で打ち切られる。
- 依存の導入のステップは 5 分、解析のステップは 15 分、`claim` の前の準備から `finish` までを含むジョブ全体は 25 分で打ち切る。解析は 10 分以内（NFR-6）なので、
  残りの 10 分で準備と `finish` を済ませ、Worker の 30 分より先に終わらせる。
- `claim` と `finish` の要求も、4.6 の解析のコマンドと同じ規則で送る（要求ごとの OIDC トークン、60 秒、再試行しない、転送をたどらない、トークンをログに出さない）。
- Worker の URL（8 章）は、`analyze.yml` の `env:` に直接書く。秘密ではなく、`vars` にするとダッシュボードの設定が増えるためである。
- ワークフロー全体のログにも 4.6 の規則を当てる。出すのは件数・媒体名・失敗の理由と要求先の URL だけで、記事の本文・タイトル・語、応答の本文、
  トークンは出さない。
- Worker を公開するまで `claim` は必ず失敗するので、`main` に入れた直後に `gh workflow disable analyze.yml` で止め、公開（8 章）の後に
  `gh workflow enable analyze.yml` で動かし始める。失敗を成功として扱うと、公開した後の障害に気づけない（2026-12-21 オーナー承認、#6）。

### 4.6 解析のコマンド

`analyze.yml` は、渡された依頼の解析を次のコマンドで行う。

```text
python -m tech_blog_wordcloud analyze --run-id <runId> --worker-url <Worker の URL>
```

1. `GET /api/internal/analysis-config` で設定を取る。
2. 両方のアカウントが未設定なら、何も取得・登録せずに成功で終わる（4.1）。
3. 記事を取得する（4.1）。取得しようとした媒体がすべて失敗したら、登録せずに失敗で終わる（3.3）。
4. 文章を取り出し（4.2）、語を数え（4.3）、単位ごとに集計する（4.4）。
5. `PUT /api/internal/results` で登録する。

- 終了コードは、成功が 0、失敗が 1 である。設定を取れない、ユーザー辞書を作れない、登録できない（200・204 以外の応答、通信の失敗、時間切れ）ときも失敗とする。
  プログラムの誤りは 2 とし、例外の型と場所だけを出す。0 以外は、ワークフローではどれも失敗である。
- `claim` と `finish` は呼ばない。ワークフローが `claim` を呼び、終了コードを見て `finish` を送る。
- Worker への要求のたびに、`ACTIONS_ID_TOKEN_REQUEST_URL` へ audience `tech-blog-wordcloud` を付けて OIDC トークンを取り直す。
  トークンの期限は短く、取得に約 5 分かかる解析の終わりには切れているためである。トークンはログに出さない。
- Worker とトークンの発行元への要求は、1 件 60 秒で打ち切り、再試行しない。転送（3xx）はたどらない。
- 標準出力と標準エラーに出すのは、件数、媒体名、失敗の理由と要求先の URL だけである。記事の本文・タイトル・語と、応答の本文は出さない。
  通信の失敗は例外の型名だけを出す。httpx の文言は、壊れた応答やヘッダーの中身を含むことがある。

テストの入口は `tech_blog_wordcloud.analyze` の次の関数である。媒体・Worker・トークンの発行元への要求は、すべて `transport` を通る。
`environ` は上の 2 つの `ACTIONS_ID_TOKEN_REQUEST_*` を読む環境変数で、戻り値は終了コードである。

```python
async def analyze(
    run_id: int,
    worker_url: str,
    *,
    environ: Mapping[str, str],
    transport: httpx.AsyncBaseTransport | None = None,
) -> int
```

## 5. ワードクラウドの描画

- wordcloud2.js で `<canvas>`（1280×720）に描く。回転しない（`rotateRatio: 0`）、配置の候補を混ぜない（`shuffle: false`）。
  同じ語と頻度、同じ上限なら、毎回同じ画像になる（試作で、2 回描いた PNG が一致することを確かめた）。
- 文字の大きさは、頻度を最小から最大の間で 0〜1 にし、平方根をとって、最小の大きさから最大の大きさに割り当てる。
  描く語の頻度がすべて同じとき（1 語だけのときを含む）は、すべて最大の大きさにする。
- 最大の大きさは 120px から始め、語の面積の合計が画像の面積の 70% 以下になるまで 1px ずつ下げる（下限は 2px）。最小の大きさは 14px で、
  最大の大きさの半分が 14px を下回るときは、その半分にする。頻度の違いが大きさに残るようにするためである。
  - 語の面積は、幅と高さのそれぞれに、配置の格子 1 つ分（8px）を足して求める。字が一部だけかかった格子も、まるごと使われるためである。幅は、大きさに文字数を掛けて見積もる。
    U+00FF 以下の文字は半角とみなして 0.6 文字と数える。実際の幅を測らないのは、フォントの状態で結果が変わらないようにするためである。
  - 描く前に合計を見るのは、入りきらない語を下の 3/4 の縮小で 1 語ずつ直すと、そのたびに置ける場所を画像全体から探し直し、
    同じ頻度の語が多い単位で 4〜11 秒かかる主な原因の 1 つになるためである（#20）。70% は、#20 の 3 つの分布で縮小が 1 度も起きず、
    Acceptance Test の分布の見た目がほとんど変わらない値として、試作で決めた。
- 大きさは、下の 3/4 の縮小をした後も含めて、四捨五入して整数の px にする。Chromium は大きさの近いフォントを使い回すため、
  小数のままだと直前に描いた内容によって字の形が変わり、同じ語でも PNG が一致しなくなる。
  1px に満たない大きさだけは丸めない。丸めて 0px になると、ライブラリが語を黙って省くためである。
- それでも画像に収まらない語（画像の幅より長い語、置く場所の残っていない語）は、収まるまで大きさを 3/4 ずつ縮めて描く。
  語を黙って省くと、表にある語が画像に無いことになるためである。
- 色は colormap `cool`。順位 `r`（0 始まり）、語数 `n` に対し `t = r / max(n - 1, 1)`、色は `rgb(255t, 255(1 - t), 255)`。
  画面の基調色（サクラピンク）とは別に、語の色はこの規則で決める。
- 背景は `#0b1020`（濃紺）。`cool` の色はどれも明るく、白い背景では水色が読みにくいためである。
- フォントは Noto Sans JP（太字）。読み込みが終わってから描く。
- 単語数を変えたときは API を呼ばず、読み込み済みの 300 語から描き直す。300 語までを 1 秒以内に描き直す（NFR-5）。時間は実行環境で変わるので CI の合否にせず、描き方を変える PR で測って記録する。
- PNG は `canvas.toBlob` で作り、ファイル名は `wordcloud-<unit_type>-<unit_key>-<語数>.png` とする（`:` は `-` に置き換える。語数は表示中の単語数で、描いた語の数ではない）。

### 5.1 アクセス解析とお問い合わせ

- 計測は Google Analytics 4（測定 ID `G-P773QEES6J`）で行う。タグは `web/app/src/analytics.ts` が、閲覧画面とプライバシーポリシーだけに入れる。
  管理サイトには入れない（本人しか使わず、Google のスクリプトを動かす理由が無いため）。
- ホスト名が公開中のもの（`tech-blog-wordcloud.kishimin.workers.dev`）のときだけ動かす。ビルドの環境変数で分けると、E2E と本番が同じビルドなので、テストのアクセスまで計測してしまう。
- 同意モードの初期値は、広告に関する 3 つをどの地域でも拒否、計測の Cookie（`analytics_storage`）を EEA・英国・スイスだけ拒否とする。同意を求めるバナーは出さないので、これらの地域では Cookie を保存しないままになる。
- GA4 の拡張計測機能の「ブラウザの履歴イベントに基づくページの変更」は切っておく。画面は単位や単語数を変えるたびに URL を置き換えるので、入れておくと 1 回の訪問が何回もの閲覧として数えられる。
- お問い合わせは Google フォームへのリンクにする。Worker で受けると、迷惑な送信を防ぐ仕組み（Turnstile）に secret が要り、NFR-3 に反する。フォームはメールアドレスを集めない。

## 6. セキュリティ

| 対象 | 対策 |
| --- | --- |
| 管理サイト | Cloudflare Access のアプリケーションで `/admin*` と `/api/admin/*` を保護し、許可はオーナーのメールアドレス 1 つ |
| 管理サイトの配信 | Worker の `/admin` と `/admin/*` は、管理用 API と同じ JWT の検証を通ったときだけ Static Assets（`ASSETS`）を返す。失敗は 403。`Content-Security-Policy: frame-ancestors 'none'` を付け、他サイトの画面に重ねて操作させられないようにする。スクリプトとスタイルは閲覧画面と同じ場所（`/assets/`）に置き、誰でも読めるので、秘密を書かない。`wrangler.jsonc` の `run_worker_first` に `/admin`・`/admin/*`・`/api/*` を書き、Static Assets より先に Worker を動かす |
| 管理用 API | Worker が `Cf-Access-Jwt-Assertion` を、チームのドメインの公開鍵（`<ACCESS_TEAM_DOMAIN>/cdn-cgi/access/certs`）で検証する。RS256 の署名、`iss = ACCESS_TEAM_DOMAIN`、`aud` に `ACCESS_AUD` を含むこと、期限をすべて確かめる。失敗は 403。`ACCESS_TEAM_DOMAIN` か `ACCESS_AUD` が無い・空なら、すべて 403 にする |
| 管理用 API への他サイトからの要求 | Access の cookie はブラウザが自動で送るので、`GET` 以外で `Origin` が Worker 自身と違う要求は、JWT が正しくても 403 にする。ブラウザは他サイトへの変更の要求に必ず `Origin` を付けるので、`Origin` が無い要求は通す |
| 内部 API | `Authorization: Bearer <GitHub Actions の OIDC トークン>` を検証する。署名（`https://token.actions.githubusercontent.com/.well-known/jwks`）、`iss`、`aud = tech-blog-wordcloud`、期限、`repository = kishimin/tech-blog-wordcloud`、`workflow_ref = kishimin/tech-blog-wordcloud/.github/workflows/analyze.yml@refs/heads/main` をすべて確かめる。失敗は 401 |
| プレビュー URL | `wrangler.jsonc` で `preview_urls: false`、`workers_dev: true` を明示する |
| 設定値 | 本番に渡してはならない値を `wrangler.jsonc` の既定環境に置かない。開発用は `.dev.vars`（ADR-0075） |
| 内部 API の入力 | 本文は zod で検証する。違反の範囲は `docs/api-design.md` の `PUT /api/internal/results` に定める |
| 入力 | 管理用 API の入力は zod で検証する。語は 1〜50 文字、前後の空白を除き、NFKC で正規化する |

## 7. 品質と CI

### 7.1 ワークフロー

| ワークフロー | きっかけ | 内容 |
| --- | --- | --- |
| `ci-pull-request.yml` | `pull_request`（path filter なし） | 下表の検査をすべて行う。必須チェックはこのワークフローのジョブだけ（ADR-0042） |
| `analyze.yml` | 5 分ごとの設定の `schedule`・`workflow_dispatch` | 依頼の確認と解析（4.5）。権限は `contents: read` と `id-token: write` だけ |
| `mutation-weekly.yml` | 毎週月曜 4:00 JST・手動 | Stryker と mutmut の全体実行。80% 未満なら Issue を立てる |

`ci-pull-request.yml` の `pull_request` は、`types` に `opened`・`synchronize`・`reopened`・`labeled`・`unlabeled` を含み、
`branches` と `branches-ignore` で絞らない。前の 3 つは、PR を開いたとき、コミットを足したとき、開き直したときに検査するためである。
後の 2 つは、`acceptance-lock` が `atdd-unlock-approved` ラベルの有無で判定を変えるためである。`labeled` が無いと、ラベルを付けても
検査がやり直されず、`unlabeled` が無いと、ラベルを外した後も、付いていたときの成功が残る。`branches` で絞ると、対象外のブランチへの PR が
検査されない。

全体のスコアは、ツールごとに、検出したミュータント（Stryker は killed と timeout、mutmut は killed と timeout）の数を、
検出したものと生き残ったもの（survived と no coverage）の合計で割った値とする。範囲は、Python は `analysis/src` のすべて、
TypeScript は `web/**/src` のすべてである。ソースの隣に置いたテスト（`.test.ts(x)`・`.spec.ts(x)`）は、測る対象のコードではないので範囲に含めない。

### 7.2 PR の検査

| 技術 | 整形 | Lint・静的解析 | 型 | テスト・ゲート |
| --- | --- | --- | --- | --- |
| Python | `ruff format --check` | `ruff check`（`select = ["ALL"]`、除外は理由付きで設定ファイルに書く） | pyright `strict` | pytest、カバレッジ 80%（行・分岐）、mutmut（変更したモジュール） |
| TypeScript | Biome（format） | ESLint（typescript-eslint `strictTypeChecked`・`stylisticTypeChecked`、react-hooks、jsx-a11y） | `tsc --noEmit`（`strict`、`noUncheckedIndexedAccess`、`exactOptionalPropertyTypes`） | Vitest、カバレッジ 80%（行・分岐・関数・文）、Stryker（変更したファイル、`break: 80`） |
| SQL（D1） | ― | ― | ― | マイグレーションを Miniflare の D1 に適用して検証（`typescript` ジョブの Vitest） |
| 画面 | ― | ― | ― | Playwright の E2E と Acceptance Test、axe |
| Markdown | ― | markdownlint-cli2 | ― | ― |
| ワークフロー | ― | actionlint、zizmor | ― | action の SHA 固定を検査 |
| リポジトリ全体 | ― | gitleaks | ― | Acceptance Test の無改変検査（merge base から、ADR-0067・0073） |

- `ci-pull-request.yml` のジョブは `python`、`typescript`、`markdown`、`workflows`、`secrets`、`acceptance-lock`、
  `mutation-python`、`mutation-typescript` とする。
- 画面の検査（Playwright と axe）は、`typescript` ジョブの最後に行う。ジョブは 8 つに固定しているため、別のジョブにしない。
  画面は Vite でビルドした成果物を `vite preview` で配信し、公開 API の応答はテストが返す。Worker も外部の通信も使わない。
- SQL（D1）と画面の行は、対象のコードを置く Issue（SQL は D1 の Issue #3、画面は閲覧画面の Issue #7）で
  `ci-pull-request.yml` へ加える。開発基盤の Issue（#2）の時点では、検査する対象のコードがまだ無い（2026-12-18 オーナー承認）。
- カバレッジの閾値は `pull_request` でだけ強制する（ADR-0065）。集計の単位は、Python は `analysis/src` 全体、
  TypeScript は `web/**/src` 全体である。Python の coverage.py は文の実行を行として数え、関数の指標を持たないので、行と分岐で判定する。
- 抑制コメント（`# noqa`、`eslint-disable`、`@ts-expect-error`、`# pyright: ignore`）は、理由を同じ行に書いたものだけを許し、Lint で検査する。
  理由は、マーカー（と対象の規則名）の後ろに ` -- ` で区切って書く、空白だけではない文字列である（例: `# noqa: E501 -- 長い URL`）。
  ESLint の指令の説明と同じ形で、ruff と pyright もこの形の抑制を認める。
  同じ検査を黙らせる別の書き方（`# ruff: noqa`・`# ruff: disable`・`# ruff: ignore`、`# type: ignore`、`# pyright: strict` 以外の
  `# pyright:` の設定）にも、同じ形の理由を求める。理由の無い抑制の抜け道になるためである。
- 検査をその場で外す `gitleaks:allow` は無視し、`.github` の中の `zizmor: ignore` は書けば失敗にする。
- gitleaks の既定の規則はすべて使う。例外は `.gitleaks.toml` に書いた `ACCESS_AUD` の値 1 つとの完全一致だけで（2026-12-25 オーナー承認、#9）、
  増えたり広がったりすれば `python` ジョブのテストが失敗する。Access のアプリケーションを作り直したら、この値も直す。
- Stryker の PR 実行は、merge base から変更した `web/**/src` のファイルだけを `--mutate` に渡す。対象が無ければ成功とする。
  `--mutate` は設定ファイルの除外ごと置き換えるので、テストは渡す前に除く。
- mutmut の PR 実行は、merge base から変更した `analysis/src` のファイルのミューテーションスコアが 80% 未満なら失敗とし、
  対象が無ければ成功とする。変更したファイルにミュータントが1つも無いとき（コードの無いモジュールなど）も成功とする。
  `mutmut run` はミュータントの名前のパターンを受け取るので、変更したファイルのモジュール名を渡して絞る。

### 7.3 テストのサイズ

ADR-0004 に従う。

| サイズ | 範囲 | 例 |
| --- | --- | --- |
| small | 1 プロセス、I/O なし | 本文の抽出、語の判定、集計、色と大きさの計算 |
| medium | ローカルの依存（Sudachi の辞書、Miniflare の D1、スタブの HTTP） | Sudachi の解析、Worker の API、取得のリトライ |
| large | ブラウザ（Playwright）、公開中のサイト | 閲覧画面と管理サイトの E2E、Acceptance Test、公開中のサイトの E2E |

Worker のテストは、Node の Vitest から Miniflare の D1 に `web/migrations/` を適用し、Hono のアプリへ直接要求を渡して行う。
`@cloudflare/vitest-pool-workers` は Vitest 4 までの対応で、このリポジトリの Vitest 5 では使えない（2026-12-19 に確認）。

Worker のアプリは `web/worker/src/app.ts` の `createApp({ now, jwks })` で作り、現在時刻と OIDC の公開鍵を引数で受け取る。
本番の入口は実際の時刻と GitHub の JWKS を渡し、テストは固定の時刻と、その場で作った鍵を渡す。
管理用 API の公開鍵は、省略できる引数 `accessJwks: (teamDomain: string) => JWTVerifyGetKey` で受け取る。渡さなければ管理用の経路はすべて 403 になる。
本番の入口は、チームのドメインの公開鍵を取りに行く関数を渡す。`ACCESS_TEAM_DOMAIN` と `ACCESS_AUD` は識別子なので `env` から読む（8 章）。
差し替えを環境変数や `wrangler.jsonc` の値では受け付けない。本番で検証を緩める入口になるためである。
内部 API のテストは、依頼を 3.1 の `analysis_runs` へ SQL で直接入れ、状態も同じ表から読む。

管理サイトの受け入れ条件は 2 つの層で確かめる。依頼が入ること、`analysis-config` に出ること、403、変更と依頼が両方入るかどちらも入らないことは
Worker のテストで、操作に対して送る要求と表示は、管理用 API の応答をテストが返す画面のテストで確かめる。
保存の途中の失敗は、テスト用の D1 に `RAISE(ABORT)` のトリガーを足して起こす。Worker に失敗を起こす入口は作らない。

Worker の Acceptance Test は `acceptance/` に置き、`typescript` ジョブの Vitest で動かす（ADR-0069 に従い、ファイル名を列挙する）。
画面の Acceptance Test も `acceptance/` に置き、`web/playwright.config.ts` の `testMatch` にファイル名を列挙して動かす。
公開中のサイトの E2E は `web/e2e/` に置き、`bun run --cwd web e2e:production` で動かす。ほかのテストは API の応答を差し替えるので、
デプロイの失敗、空の D1、Access の設定の漏れを見つけられない。それを補うためのもので、次のように作る。

- Acceptance Test には入れず、`pull_request` の CI でも動かさない。見ているのは公開中の版で、PR の変更ではないためである。
- 読むだけにする。ログイン、設定の保存、解析の依頼、フォームの送信をしない。管理用 API には `GET` だけを送る。
- 記事は増えて変わるので、語や数をテストに書かない。画面の表示は、その画面が受け取った API の応答と比べる。
- Google Analytics への通信を止め、テストのアクセスを計測に含めない。

デプロイの設定は、動かして分かる振る舞いだけを Acceptance Test で確かめ、`wrangler.jsonc` などに書いた値は `web/worker/tests/` の
通常のテストで確かめる。設定の値は後で正当に変わることがあり、Acceptance Test に固定すると直せなくなるためである（2026-12-25 オーナー承認、#9）。

## 8. デプロイ

- Cloudflare の Workers Builds をこのリポジトリと連携し、`main` への push でビルドとデプロイを Cloudflare 側で行う。
  GitHub Actions にデプロイのジョブを置かないので、Cloudflare の API トークンを GitHub に置かない。
  - ルートディレクトリ: `web/`
  - ビルドコマンド: `bun install --frozen-lockfile && bun run build`
  - デプロイコマンド: `bunx wrangler d1 migrations apply DB --remote && bunx wrangler deploy`
  - 対象ブランチ: `main` だけ（PR のブランチはデプロイしない）
- ビルドの出力は、閲覧画面が `app/dist/index.html`、管理サイトが `app/dist/admin/index.html`、Worker が `worker/dist/index.js` である。
  Worker のビルドは `wrangler deploy --dry-run` で行い、Cloudflare へ送らずに、束ねられないコードと誤った設定をデプロイの前に見つける。
- `web/wrangler.jsonc` に、Worker 名 `tech-blog-wordcloud`、Static Assets（`app/dist`、束縛名 `ASSETS`）、D1（3.1）、
  `ACCESS_TEAM_DOMAIN` と `ACCESS_AUD`（秘密情報ではない識別子）を書く。Worker の secret は、解析を起動するトークンだけを使う（8.2）。
- 手元で Worker を動かすときの `ACCESS_TEAM_DOMAIN` と `ACCESS_AUD` は、`web/.dev.vars.example` を `web/.dev.vars` へ写して使う（ADR-0075）。
  架空の値なので、手元の Worker は本番のチームのトークンを受け付けない。
- wrangler は `web/package.json` で版を固定する。`bunx` は導入済みの版を使う。
- Bun は `web/package.json` の `packageManager` で CI と同じ版に固定する。指定しないと Workers Builds は自身の既定の版を使い、
  CI で確かめていない版でビルドすることになる。CI の版を上げるときは一緒に上げる。
- `wrangler.jsonc` の `send_metrics` は `false` にする。PR の検査でも wrangler を動かすので、検査から Cloudflare へ利用状況を送らないためである。
- `compatibility_date` は、Worker のテストが Miniflare に渡す日付と同じにする。上げるときは両方を上げ、テストで確かめる。

Cloudflare 側は次のとおり作成済みである（2026-12-17）。

| 項目 | 値 |
| --- | --- |
| 本番の URL | `https://tech-blog-wordcloud.kishimin.workers.dev` |
| Access のアプリケーション | `tech-blog-wordcloud`（セルフホスト型、宛先 `/admin` と `/api/admin`） |
| Access のポリシー | `tech-blog-wordcloud owner only`（Allow、オーナーのメールアドレス 1 つ） |
| `ACCESS_TEAM_DOMAIN` | `https://misty-hall-1743.cloudflareaccess.com` |
| `ACCESS_AUD` | `6f188fb46308d295ab538e32ad868b27e5eb03e376a9a7b1d2391239c29bc499` |

Access の宛先がパスの配下（`/admin/...`、`/api/admin/...`）まで含むかは、まだ確かめていない。管理サイトの Issue（#8）の時点では
Worker が公開されていないので、公開した後（#10 の手順 5 の後）に確かめ、含まなければ宛先に配下のパターンを足す。いずれにしても Worker 自身の JWT 検証（6 章）が、
Access の設定に漏れがあった場合の二重の守りになる。

- Workers Builds の連携と Access のアプリケーションの作成は、Cloudflare のダッシュボードで行う（#10）。

## 8.1 Workers Builds の確認事項

Workers Builds が自動で作るビルド用のトークンに、D1 の編集権限は**無い**（2026-12-23 に[公式文書](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/)で確認。文書の更新日は 2026-12-09）。
文書が挙げる権限は、Account Settings（読み取り）、Workers Scripts・Workers KV Storage・Workers R2 Storage・Workers Routes（編集）、
User Details・Memberships（読み取り）である。実物のトークンは、連携（#10 の手順 4）の前なのでまだ見ていない。

このままでは、デプロイコマンドの前半（マイグレーションの適用）が失敗し、`&&` の後ろの Worker のデプロイは行われない。
そこで、#10 の手順 4 で、自動で作られたトークンにアカウントの D1 の「編集」を足す。既にあるトークンの権限を足すだけなので、トークンは増えず、
GitHub にも Worker にも値を置かない（NFR-3）。マイグレーションは Workers Builds が適用する（NFR-14）。

## 8.2 解析を起動するトークン

オーナーが GitHub で作り、Cloudflare のダッシュボード（Worker の Settings → Variables and Secrets）に、種類を Secret として入れる。デプロイしても消えない。

| 項目 | 値 |
| --- | --- |
| 名前 | `GITHUB_DISPATCH_TOKEN` |
| 種類 | GitHub の fine-grained personal access token |
| 対象 | `kishimin/tech-blog-wordcloud` だけ |
| 権限 | Actions の Read and write だけ（Metadata の読み取りは自動で付く） |
| 期限 | 366 日（組織の上限。無期限は選べない）。2026-12-28 に作るものは 2027-12-29 に切れるので、その前に作り直す |

この権限で漏れたときにできることは、このリポジトリのワークフローの起動・停止・取り消しと、実行の記録の削除までで、コードは変えられない。
失効すると、Worker のログに `analysis_start_failed 401` が出て、起動は GitHub の `schedule` だけになる。作り直して同じ名前で入れ直す。

## 9. 未決事項と確かめること

| 事項 | 扱い |
| --- | --- |
| 両方のアカウントが未設定、または取得がすべて失敗したときの扱い（3.3・4.1） | 要件に無いため、どちらも前回の結果を残す側に倒した（両方未設定は成功、すべて失敗は失敗として終える）。変えるときはオーナーの指示で要件ごと直す |
| 300 語の描き直しの時間（NFR-5） | #20 の PR で、3 つの分布の実測を記録する。描き方や語の上限を変える PR では測り直して記録し、1 秒を超えたら、NFR-5 を満たしていないと PR に書いて Issue を立てる |
| 解析全体の時間（NFR-6） | 公開前には測れないので、#10 の手順 5 の後に測る（2026-12-21 オーナー承認） |
| `PUT /api/internal/results` の CPU 時間（NFR-13） | 無料枠は 1 要求 10 ms で、300 本・各 300 語の登録は超えうる。手元（Node）の実測は `parseResults` が約 152 ms で、うち並べ替えが約 97 ms（比較で配列を作らない形にする前の値）。#10 の手順 5 の後に本番で測り、超えるなら登録を分ける |
| Access の宛先がパスの配下まで含むか | #10 の手順 5 の後に確かめる（8 章） |
| Workers Builds のビルド用トークンの D1 権限 | 公式文書では無い。#10 の手順 4 で足し、最初のデプロイの記録で、マイグレーションが適用されたことを確かめる（8.1） |

## 10. 要件との対応

要件ごとに、それを満たす設計の場所を示す。「設計」はこの文書、「API」は `docs/api-design.md`、「画面」は `docs/ui-design.md` である。
章を動かすときは、この表も直す。

| 要件 | 定めている場所 |
| --- | --- |
| FR-1、FR-2 | 設計 4.1 |
| FR-3 | 設計 4.1、API の `/api/admin/settings` |
| FR-4 | 設計 3.3、API の `PUT /api/internal/results`（`failedSources`） |
| FR-5、FR-6 | 設計 4.2 |
| FR-7、FR-8、FR-9、FR-10、FR-11 | 設計 4.3 |
| FR-12 | 設計 3.2・4.4 |
| FR-13 | 設計 3.1（`clouds`）・4.4 |
| FR-14、FR-15、FR-16 | 画面 2 章、公開 API |
| FR-17 | 設計 5 章、画面 2 章 |
| FR-18、FR-19 | 画面 2 章 |
| FR-20、FR-21、FR-22、FR-23 | 画面 3 章、管理用 API |
| FR-24 | 管理用 API（変更と依頼を同じ batch で入れる）、画面 3 章 |
| FR-25、FR-26 | 画面 3 章、API の `/api/admin/analysis` |
| FR-27、FR-28、FR-29 | 設計 4.5 |
| NFR-1、NFR-2 | 設計 6 章 |
| NFR-3 | 設計 1・6・8 章 |
| NFR-4 | 設計 6 章 |
| NFR-5 | 設計 5 章 |
| NFR-6 | 設計 4.1 |
| NFR-7、NFR-8、NFR-9、NFR-10、NFR-11、NFR-12 | 設計 7 章 |
| NFR-13 | 設計 1 章・4.5・8 章 |
| NFR-14 | 設計 8 章 |
| NFR-15 | 設計 7.2、画面 1・2 章 |
