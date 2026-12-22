import "@fontsource/noto-sans-jp/400.css";
import "@fontsource/noto-sans-jp/700.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles.css";
import { createAdminApi } from "./admin-api";
import { AdminPage } from "./admin-page";
import "./admin.css";

const api = createAdminApi((url, init) => fetch(url, init));

createRoot(document.getElementById("root") ?? document.body).render(
  <StrictMode>
    <AdminPage api={api} />
  </StrictMode>,
);
