// Renders icon.svg to icon.ico (16 to 256 pixels, PNG inside) for the Windows build, and icon-256.png for docs.
// Needs Playwright (any recent version with Chromium): node build.cjs
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256];

(async () => {
  const svg = fs.readFileSync(path.join(__dirname, "icon.svg"), "utf8");
  const browser = await chromium.launch();
  const images = [];
  for (const size of SIZES) {
    const page = await browser.newPage({ viewport: { width: size, height: size }, deviceScaleFactor: 1 });
    await page.setContent(
      `<style>html,body{margin:0;background:transparent}svg{display:block;width:${size}px;height:${size}px}</style>${svg}`
    );
    images.push({ size, png: await page.screenshot({ omitBackground: true }) });
    await page.close();
  }
  await browser.close();

  // ICO: 6-byte header, 16-byte entry per image, then the PNGs (allowed since Windows Vista).
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(images.length, 4);
  let offset = 6 + 16 * images.length;
  const entries = images.map(({ size, png }) => {
    const entry = Buffer.alloc(16);
    entry.writeUInt8(size >= 256 ? 0 : size, 0);
    entry.writeUInt8(size >= 256 ? 0 : size, 1);
    entry.writeUInt16LE(1, 4); // colour planes
    entry.writeUInt16LE(32, 6); // bits per pixel
    entry.writeUInt32LE(png.length, 8);
    entry.writeUInt32LE(offset, 12);
    offset += png.length;
    return entry;
  });
  fs.writeFileSync(path.join(__dirname, "icon.ico"), Buffer.concat([header, ...entries, ...images.map((i) => i.png)]));
  fs.writeFileSync(path.join(__dirname, "icon-256.png"), images[images.length - 1].png);
  console.log(`icon.ico: ${SIZES.join(", ")} pixels`);
})();
