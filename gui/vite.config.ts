import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";
import { parseCopy } from "./src/copy/parse.ts";

const docs = resolve(import.meta.dirname, "../docs/gui");

// `import copy from "virtual:copy"` gives the app's text, read from the copy document and the error catalogue
function copyPlugin(): Plugin {
  const id = "virtual:copy";
  const files = [resolve(docs, "copy.md"), resolve(docs, "errors.md")];
  return {
    name: "youdemall-copy",
    resolveId: (source) => (source === id ? "\0" + id : undefined),
    load(loaded) {
      if (loaded !== "\0" + id) return;
      files.forEach((file) => this.addWatchFile(file));
      const [copyMd, errorsMd] = files.map((file) => readFileSync(file, "utf8"));
      return `export default ${JSON.stringify(parseCopy(copyMd, errorsMd))};`;
    },
  };
}

// Strict Content-Security-Policy for the built app served by pywebview's local HTTP server.
// Only applied on production builds so Vite's dev HMR preamble keeps working.
const CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self'",
  "img-src 'self' data: http://127.0.0.1:*",
  "media-src 'self' http://127.0.0.1:*",
  "frame-src 'self' http://127.0.0.1:*",
  "connect-src 'self' http://127.0.0.1:*",
  "object-src 'none'",
  "base-uri 'self'",
].join("; ");

function cspPlugin(): Plugin {
  return {
    name: "youdemall-csp",
    apply: "build",
    transformIndexHtml() {
      return [
        { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CSP }, injectTo: "head-prepend" },
      ];
    },
  };
}

export default defineConfig({
  // the built page is opened from disk by pywebview, so every path is relative
  base: "./",
  plugins: [react(), tailwindcss(), copyPlugin(), cspPlugin()],
  server: { fs: { allow: [".", docs] } },
  build: { outDir: "dist", assetsInlineLimit: 0, chunkSizeWarningLimit: 800 },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"] },
});
