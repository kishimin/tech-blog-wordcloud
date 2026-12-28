import "@fontsource/noto-sans-jp/400.css";
import "@fontsource/noto-sans-jp/700.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { startAnalytics } from "../analytics";
import "../styles.css";
import { PrivacyPage } from "./privacy-page";

startAnalytics(window);

createRoot(document.getElementById("root") ?? document.body).render(
  <StrictMode>
    <PrivacyPage />
  </StrictMode>,
);
