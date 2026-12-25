import { msw } from "msw/vite";
import { defineConfig, mergeConfig } from "vite";
import base from "./vite.config.ts";

const path = (file: string) => new URL(file, import.meta.url).pathname;

// The app the Playwright suite runs against (playwright.config.ts): a build in a directory of its own, with the mock
// API inside. Build it with `--mode development`, so it gets the dev server's settings (.env.development). The
// production service worker has its own suite (playwright.signage.config.ts).
export default defineConfig((env) =>
  mergeConfig(base(env), {
    // The app only starts the mock API in development and only registers its own worker in production.
    define: {
      "import.meta.env.DEV": "true",
      "import.meta.env.PROD": "false",
      "import.meta.env.VITE_MSW": JSON.stringify("true"),
    },
    plugins: [msw({ mode: "worker-only" })],
    build: {
      outDir: "node_modules/.e2e-dist",
      emptyOutDir: true,
      rolldownOptions: {
        input: { index: path("./index.html"), mocks: path("./e2e/mocks.ts") },
        // Vite drops the exports of entry modules otherwise.
        preserveEntrySignatures: "allow-extension",
        output: {
          minify: false,
          entryFileNames: ({ name }: { name: string }) =>
            name === "mocks" ? "e2e/[name].js" : "assets/[name]-[hash].js",
        },
      },
    },
  }),
);
