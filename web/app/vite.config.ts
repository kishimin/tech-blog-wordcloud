import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const page = (path: string): string =>
  fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  root: import.meta.dirname,
  // Several pages: an unknown path must not show the viewing page in place of the admin site.
  appType: "mpa",
  plugins: [react()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rolldownOptions: {
      // The admin page lies below /admin, which Access and the Worker guard. Its scripts and styles
      // are public like those of the viewing page, so they must never hold anything secret.
      input: [
        page("index.html"),
        page("privacy/index.html"),
        page("admin/index.html"),
      ],
    },
  },
});
