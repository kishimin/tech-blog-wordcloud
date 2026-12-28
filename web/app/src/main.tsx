import "@fontsource/noto-sans-jp/400.css";
import "@fontsource/noto-sans-jp/700.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import wordCloud from "wordcloud";
import { startAnalytics } from "./analytics";
import { createRenderCloud } from "./cloud-renderer";
import { createPublicApi } from "./public-api";
import { savePng } from "./save-png";
import "./styles.css";
import { ViewingPage } from "./viewing-page";

startAnalytics(window);

const api = createPublicApi((url, init) => fetch(url, init));
const renderCloud = createRenderCloud({
  wordCloud,
  loadFont: (font, text) => document.fonts.load(font, text),
});

const reloadPage = (): void => {
  window.location.reload();
};

createRoot(document.getElementById("root") ?? document.body).render(
  <StrictMode>
    <ViewingPage
      api={api}
      renderCloud={renderCloud}
      savePng={savePng}
      reloadPage={reloadPage}
    />
  </StrictMode>,
);
