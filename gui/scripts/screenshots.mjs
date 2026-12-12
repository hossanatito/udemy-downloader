// Screenshots of every step with the mock bridge, in light and dark, for reviewing the screens.
//   npm run build && npm run screenshots            -> gui/screenshots/*.png at the window's size (1040x720)
//   npm run screenshots -- --scale 2 --out ../docs/gui/screens
// Uses the Playwright that is installed with the system (require("playwright")), not a project dependency.

import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { preview } from "vite";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const args = process.argv.slice(2);
const option = (name, fallback) => {
  const index = args.indexOf(`--${name}`);
  return index >= 0 ? args[index + 1] : fallback;
};
const scale = Number(option("scale", "1"));
const out = resolve(option("out", "screenshots"));
const only = option("only", "");
mkdirSync(out, { recursive: true });

const link = "https://www.udemy.com/course/watercolour-first-wash/";

// each shot: the address to open, then what to do before taking the picture
const shots = {
  "1-sign-in": { query: "", run: async (page) => page.getByRole("heading", { name: "Sign in" }).waitFor() },
  "2-sign-in-checked": {
    query: "",
    run: async (page) => {
      await page.getByRole("button", { name: "Check" }).click();
      await page.getByText("Signed in as").waitFor();
    },
  },
  "3-sign-in-error": {
    query: "scenario=signed-out",
    run: async (page) => {
      await page.getByRole("button", { name: "Check" }).click();
      await page.getByRole("alert").waitFor();
    },
  },
  "4-course-empty": { query: "step=course", run: async (page) => page.getByText("No courses yet").waitFor() },
  "5-course-loading": {
    query: "step=course",
    run: async (page) => {
      await page.getByLabel("Course link").fill(link);
      await page.waitForTimeout(700);
    },
  },
  "6-course": {
    query: "step=course",
    run: async (page) => {
      await page.getByLabel("Course link").fill(link);
      await page.getByRole("heading", { name: "Watercolour from the First Wash", level: 2 }).waitFor();
    },
  },
  "7-course-more": {
    query: "step=course",
    run: async (page) => {
      await page.getByLabel("Course link").fill(link);
      await page.getByRole("heading", { name: "Watercolour from the First Wash", level: 2 }).waitFor();
      await page.getByRole("button", { name: "Select none" }).click();
      await page.getByRole("button", { name: "More options" }).click();
      await page.getByRole("button", { name: "Download", exact: true }).click();
      await page.locator("main").evaluate((main) => main.scrollTo(0, main.scrollHeight));
    },
  },
  "8-course-error": {
    query: "step=course&scenario=not-enrolled",
    run: async (page) => {
      await page.getByLabel("Course link").fill(link);
      await page.getByRole("alert").waitFor();
    },
  },
  "9-download": {
    query: "step=download&speed=3",
    run: async (page) => {
      await page.getByText("Failed:").waitFor({ timeout: 60000 });
      await page.waitForTimeout(400);
    },
  },
  "10-download-offline": {
    query: "step=download&scenario=offline&speed=3",
    run: async (page) => page.getByText("No internet connection").waitFor({ timeout: 60000 }),
  },
  "11-download-cancel": {
    query: "step=download&speed=2",
    run: async (page) => {
      await page.waitForTimeout(800);
      await page.getByRole("button", { name: "Cancel" }).click();
      await page.getByRole("dialog").waitFor();
    },
  },
  "12-done": {
    query: "step=done&speed=60",
    run: async (page) => page.getByRole("heading", { name: "Done" }).waitFor({ timeout: 60000 }),
  },
  "13-settings": {
    query: "",
    run: async (page) => {
      await page.getByRole("button", { name: "Settings" }).click();
      await page.getByRole("heading", { name: "Settings" }).waitFor();
    },
  },
  "14-about": {
    query: "",
    run: async (page) => {
      await page.getByRole("button", { name: "Settings" }).click();
      await page.getByRole("button", { name: "About", exact: true }).click();
      await page.getByText("Programs included").waitFor();
      await page.getByText("FFmpeg").waitFor();
    },
  },
  "15-welcome": {
    query: "scenario=first-run-missing",
    run: async (page) => page.getByText("Some things are missing").waitFor(),
  },
  "16-sign-out": {
    query: "step=course",
    run: async (page) => {
      await page.getByRole("button", { name: "Sign out" }).click();
      await page.getByRole("dialog").waitFor();
    },
  },
  "17-about-update": {
    query: "scenario=update",
    run: async (page) => {
      await page.getByRole("button", { name: /^About/ }).click();
      await page.getByRole("button", { name: "Check for updates" }).click();
      await page.getByText("Version 2.0.0 is available.").waitFor();
    },
  },
};

const server = await preview({ preview: { port: 4179, strictPort: true, open: false }, logLevel: "warn" });
const browser = await chromium.launch();
let failed = 0;
try {
  for (const theme of ["light", "dark"]) {
    const context = await browser.newContext({
      viewport: { width: 1040, height: 720 },
      deviceScaleFactor: scale,
      colorScheme: theme,
      reducedMotion: "reduce",
    });
    for (const [name, shot] of Object.entries(shots)) {
      if (only && !name.includes(only)) continue;
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (error) => errors.push(String(error)));
      page.on("console", (message) => message.type() === "error" && errors.push(message.text()));
      try {
        await page.goto(`http://localhost:4179/?mock&${shot.query}`);
        await shot.run(page);
        await page.screenshot({ path: resolve(out, `${name}-${theme}.png`) });
        if (errors.length) throw new Error(errors.join("\n"));
        console.log(`${name}-${theme}`);
      } catch (error) {
        failed++;
        console.error(`${name}-${theme}: ${error.message}`);
      }
      await page.close();
    }
    await context.close();
  }
} finally {
  await browser.close();
  await new Promise((done) => server.httpServer.close(done));
}
process.exit(failed ? 1 : 0);
