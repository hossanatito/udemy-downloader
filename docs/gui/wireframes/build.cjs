// Builds the wireframes: fills source.html with the text from ../copy.md and ../errors.md and with Phosphor icons,
// writes index.html, then saves each frame as a PNG in light and dark. See ../README.md for how to run it.
//
//   node build.cjs <path to @phosphor-icons/core/assets/regular>

const fs = require("fs");
const path = require("path");

const here = __dirname;
const iconsDir = process.argv[2];
if (!iconsDir || !fs.existsSync(iconsDir)) {
  console.error("usage: node build.cjs <path to @phosphor-icons/core/assets/regular>");
  process.exit(2);
}

// rows of the markdown tables whose first cell is the key
function tableRows(file) {
  return fs
    .readFileSync(path.join(here, "..", file), "utf8")
    .split("\n")
    .filter((line) => line.startsWith("| ") && !line.startsWith("| --"))
    .map((line) => line.slice(2, -2).split(" | ").map((cell) => cell.trim()));
}

const copy = {};
for (const [key, text] of tableRows("copy.md")) {
  if (/^[a-z_]+\.[a-z0-9_]+$/.test(key)) copy[key] = text;
}
const errors = {};
for (const cells of tableRows("errors.md")) {
  const id = cells[0];
  if (!/^[a-z_]+$/.test(id)) continue;
  if (cells.length === 6) {
    errors[`${id}.what`] = cells[2];
    errors[`${id}.next`] = cells[3];
    errors[`${id}.button`] = cells[4];
  } else if (cells.length === 3) {
    errors[id] = cells[1];
  }
}

function fill(text, params) {
  return text.replace(/\{(\w+)\}/g, (match, name) => {
    if (!(name in params)) throw new Error(`no value for {${name}} in "${text}"`);
    return params[name];
  });
}

let used = new Set();
const html = fs
  .readFileSync(path.join(here, "source.html"), "utf8")
  .replace(/<!--[\s\S]*?-->/g, "")
  .replace(/\{\{([tei]):([^}|]+)((?:\|[^}]*)?)\}\}/g, (match, kind, key, rest) => {
    const params = Object.fromEntries(
      rest
        .split("|")
        .filter(Boolean)
        .map((pair) => pair.split("=")),
    );
    if (kind === "i") {
      const file = path.join(iconsDir, `${key}.svg`);
      if (!fs.existsSync(file)) throw new Error(`no Phosphor icon called ${key}`);
      return fs.readFileSync(file, "utf8").replace("<svg ", '<svg aria-hidden="true" ');
    }
    const table = kind === "t" ? copy : errors;
    if (!(key in table)) throw new Error(`${match}: no such key in ${kind === "t" ? "copy.md" : "errors.md"}`);
    used.add(key);
    return fill(table[key], params).trim();
  });

fs.writeFileSync(
  path.join(here, "index.html"),
  html.replace("<html", "<!-- Built by build.cjs from source.html: edit that instead. -->\n<html"),
);
console.log(`index.html: ${used.size} strings from copy.md and errors.md`);

(async () => {
  const { chromium } = require("playwright");
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1100, height: 800 }, deviceScaleFactor: 2 });
  await page.goto("file://" + path.join(here, "index.html"));
  await page.evaluate(() => document.fonts.ready);
  const usesGeist = await page.evaluate(() => document.fonts.check('15px "Geist"'));
  if (!usesGeist) throw new Error("Geist didn't load");
  const ids = await page.$$eval(".window", (frames) => frames.map((frame) => frame.id));
  fs.mkdirSync(path.join(here, "png"), { recursive: true });
  const labels = await page.$$eval(".frame-label", (nodes) => nodes.map((node) => node.textContent.split(":")[0]));
  for (const theme of ["light", "dark"]) {
    await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
    for (const [index, id] of ids.entries()) {
      const file = path.join(here, "png", `${labels[index]}-${theme}.png`);
      await page.locator(`#${id}`).screenshot({ path: file });
    }
  }
  await browser.close();
  console.log(`png/: ${ids.length} frames in light and dark`);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
