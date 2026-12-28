import { useId, type JSX, type ReactNode } from "react";
import { CONTACT_FORM_URL, PageFooter } from "../page-footer";

const Section = ({
  title,
  children,
}: {
  readonly title: string;
  readonly children: ReactNode;
}): JSX.Element => {
  const id = useId();
  return (
    <section aria-labelledby={id} className="policy">
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
};

/** Says what the pages really do: docs/design.md 5.1 and the questions of the form. */
export const PrivacyPage = (): JSX.Element => (
  <>
    <header>
      <h1>プライバシーポリシー</h1>
      <a href="/">ブログモに戻る</a>
    </header>
    <main className="policies">
      <Section title="1. 閲覧者の情報">
        <p>
          ブログモの閲覧に、氏名やメールアドレスなどの入力は必要ありません。ブログモが、閲覧者の情報を自分のデータベースに保存することはありません。
        </p>
        <p>
          サイトの配信にはCloudflareを利用しています。Cloudflareは、配信と保護のために、IPアドレスなどの通信の情報を処理します。
        </p>
      </Section>
      <Section title="2. アクセス解析">
        <p>
          アクセス状況の把握と改善のために、Google
          Analyticsを利用しています。閲覧したページ、参照元、端末やブラウザの種類、おおよその地域、ページ内のスクロールやリンクの利用といった情報が、Googleへ送信されます。計測のため、Googleがお使いのブラウザに「_ga」などのCookieを保存します。
        </p>
        <p>
          欧州経済領域（EEA）、英国、スイスからのアクセスでは、計測のCookieを保存せず、Cookieを使わない範囲の情報だけを送信します。どの地域でも、広告のための利用は許可していません。
        </p>
        <p>
          計測を望まない場合は、
          <a href="https://tools.google.com/dlpage/gaoptout?hl=ja">
            Google Analytics オプトアウト アドオン
          </a>
          をブラウザに入れてください。ブラウザの設定でCookieを無効にすると、Cookieは保存されませんが、計測は止まりません。Googleによる情報の扱いは、
          <a href="https://policies.google.com/technologies/partner-sites?hl=ja">
            Googleのサービスを使用するサイトやアプリから収集した情報のGoogleによる使用
          </a>
          をご覧ください。
        </p>
      </Section>
      <Section title="3. お問い合わせ">
        <p>
          お問い合わせは、Googleが提供する
          <a href={CONTACT_FORM_URL}>Googleフォーム</a>
          で受け付けています。お名前（ニックネーム可）、お問い合わせの種別、内容をお聞きし、対応とサービスの改善にだけ利用します。
        </p>
        <p>メールアドレスは集めないため、個別の返信はできません。</p>
      </Section>
      <p>制定日: 2026年12月28日</p>
    </main>
    <PageFooter />
  </>
);
