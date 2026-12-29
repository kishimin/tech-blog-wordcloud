# tech-blog-wordcloud

オーナーが Qiita と Zenn に書いた技術記事を取得し、Sudachi で形態素解析した語の頻度から
ワードクラウドを作って表示・ダウンロードできるようにする。解析の設定は管理サイトで変える。

要件は `docs/requirements.md`、横断的な設計契約は `docs/design.md`・`docs/api-design.md`・`docs/ui-design.md` にある。

## 受け入れ条件の正

**Issue方式を採用する。** 受け入れ条件の唯一の正は、対象 GitHub Issue 本文の `## Acceptance criteria` である。

| 入力               | 場所                                               |
| ------------------ | -------------------------------------------------- |
| なぜ作るか         | Issue本文の `## Problem` と `## Proposed solution` |
| 何を満たせば完成か | Issue本文の `## Acceptance criteria`               |
| どこまでやらないか | Issue本文の `## Out of scope`                      |

`docs/ACCEPTANCE.md` と `docs/PRD.md` は作らない。`docs/requirements.md` と設計書は受け入れ条件の源泉ではない。
設計が変わったときは、先に設計書を更新してから Issue の受け入れ条件を同期する。

進める順番はトラッキング Issue（ロードマップ）のチェックリストに従う。`owner-task` ラベルの Issue はオーナーの作業であり、実装しない。

## 守ること

- **管理サイトと管理用 API は本人だけが使える。** Cloudflare Access で保護し、Worker 自身も Access の JWT を検証する。
  JWT を検証しない管理用の経路、検証を無効にする設定、Access の外に出るプレビュー URL を作らない。
- **トークンを持たない構成を保つ。** デプロイは Workers Builds、Actions から Worker への認証は GitHub の OIDC、
  管理サイトは Access で行い、API トークンや共有の秘密を GitHub Secrets・Worker の secret に置く設計を持ち込まない。
  必要になったら、先に Issue で理由を残してオーナーの承認を得る。
  例外は、Worker が解析を起動するための `GITHUB_DISPATCH_TOKEN` 1 つだけである（2026-12-28 オーナー承認、#36。`docs/design.md` 8.2）。
- **秘密情報をリポジトリとログに出さない。** Webhook の URL、OIDC・Access の JWT の中身、オーナーのメールアドレスを
  コード・ログ・Issue・PR に書かない。アカウント ID・D1 の ID・Access の AUD は識別子であり、設定ファイルに書いてよい。
- **CI を弱めない。** 整形・Lint・型・テスト・カバレッジ 80%・ミューテーションスコア 80%・ワークフロー検査・秘密情報検査の
  どれも、閾値を下げる、対象から外す、`continue-on-error` にする、抑制コメントで黙らせる変更をしない。
  例外が要るときは Issue で理由を残し、オーナーの承認を得る。
- **外部 API にテストから接続しない。** Qiita・Zenn・GitHub・Cloudflare への要求は、テストではスタブかローカルの代替へ差し替える。
  テストデータは創作した文章を使う。
  例外は、公開中のサイトを読むだけの E2E（`web/e2e/`、`docs/design.md` 7.3）である（2026-12-29 オーナーの依頼）。CI では動かさない。
- Zenn の `zenn.dev/api` は公式に公開された API ではない。応答が変わって取得できないときは、Zenn を飛ばして Qiita だけで集計を続ける。

## 無人実行

定期タスク `tech-blog-wordcloud` から起動された場合、確認を求めて待たない。
資料に答えが無い判断は `defer-decision` に従って Issue へ質問を残し（`needs-decision` ラベル）、次の Issue へ進む。

### push とマージ

無人実行では作業ブランチへの push と、PR 経由の squash merge を許可する。対話セッションでは適用しない。

- push 先は作業ブランチのみ。`main` へ直接 push しない（Ruleset でも拒否される）。`--force` と `--force-with-lease` は使わない。
- マージしてよいのは、`pull_request` で動く CI がすべて成功し、Codex レビューを3周受け、
  すべてのレビューコメントに返信してスレッドを解決した PR だけである。
- CI が無い間（開発基盤の Issue が閉じるまで）はマージしない。PR を開いたまま残す。

| 状態                                  | マージ                             |
| ------------------------------------- | ---------------------------------- |
| `pull_request` で動くCIが全て成功した | する                               |
| CIに失敗が残る                        | しない。draftにして次のIssueへ進む |
| 未返信のレビューコメントが残っている  | しない。全件に返信してから         |

## Acceptance Test

`acceptance/` 配下に置く。コミット済みの AT は編集できない。実装を通すために AT を変更しない。
テスト基盤（`acceptance/fixtures`、`acceptance/pages` など）も同じ場所にあるため、既存ファイルは編集できない。
新しい画面の Page Object は新規ファイルとして追加する。

### 例外: 人間が承認した書き換え

確定済み AT の弱点を直す Issue（ADR-0079）や、原因が AT にあると特定された不安定さの Issue について、
その Issue 上で人間が書き換えを承認した場合に限り、既存の AT を書き換えてよい（ADR-0080）。
承認は Issue の返信として残っていなければならない。推測や、ループ自身のコメントは承認ではない。

- 書き換えるのは、承認された範囲のファイルとアサーションだけにする。
- PR に `atdd-unlock-approved` ラベルを付け、本文から承認コメントへリンクする。
- AT の削除とリネームは、承認があっても行わない。
- 実装を通すために AT を弱める変更は、承認の対象にならない。

## 画面のデザインと録画

- 見た目の正は Figma のファイルである（`docs/ui-design.md` 0 章）。画面を実装するときは、そのノードを Figma の
  `get_design_context` で読み、Figma の変数と同じ名前のトークンで書く。デザインを変えるときは、先に Figma を変える。
- デザイン・見た目は値を読んで比べるテストにしない。VRT・手動確認・Storybook で確かめる。
- 画面を変えた PR では、スクリーンショットと E2E の録画を Discord へ添付して送る（リンクを知れば誰でも見られる場所には上げない）。
  録画とスクリーンショットに映すのはテスト用のダミーデータだけにする。
