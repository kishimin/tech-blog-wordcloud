import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const page = (path: string): string =>
  fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  root: import.meta.dirname,
  // Two pages: an unknown path must not show the viewing page in place of the admin site.
  appType: "mpa",
  plugins: [react()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rolldownOptions: {
      // Below /admin, so that one rule of Access and of the Worker covers the whole page.
      input: [page("index.html"), page("admin/index.html")],
    },
  },
});
