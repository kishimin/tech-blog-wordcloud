import type { JSX } from "react";

export const CONTACT_FORM_URL =
  "https://docs.google.com/forms/d/e/1FAIpQLSfaUM5kkUBPSXUQyr6fJBFEQXAtLbQFQfGyRqPDGhfSDuvN8Q/viewform";

/** What every public page ends with. */
export const PageFooter = (): JSX.Element => (
  <footer>
    <a href={CONTACT_FORM_URL}>お問い合わせ</a>
    <a href="/privacy/">プライバシーポリシー</a>
  </footer>
);
