// Run with Node, Playwright and Chromium. Pass --pdf to refresh the printable manual.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { fileURLToPath, pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "..");
const html = path.join(root, "docs", "现场验收操作手册.html");
const pdf = path.join(root, "output", "pdf", "现场验收操作手册.pdf");

async function verify() {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: {width: 1152, height: 900}, locale: "zh-CN" });
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("request", r => { if (!r.url().startsWith("file:")) errors.push(r.url()); });
    await page.goto(pathToFileURL(html).href);
    await page.evaluate(() => document.fonts.ready);
    const info = await page.evaluate(() => ({
      ids: [...document.querySelectorAll(".sheet")].map(el => el.id),
      toc: [...document.querySelectorAll(".toc a")].map(a => a.hash.slice(1)),
      anchors: [...document.querySelectorAll('a[href^="#"]')].map(a => a.hash.slice(1)),
      files: [...document.querySelectorAll('a:not([href^="#"])')].map(a => a.href),
      images: [...document.images].filter(img => img.closest("figure")).map(img =>
        [img.alt, img.complete && img.naturalWidth > 0 && img.src === img.closest("a").href])
    }));
    assert.equal(info.ids.length, 24);
    assert.deepEqual(info.toc, info.ids);
    assert.equal(new Set(info.ids).size, info.ids.length);
    for (const id of info.anchors) assert(info.ids.includes(id), "Missing page " + id);
    for (const file of new Set(info.files)) assert(fs.statSync(fileURLToPath(file)).isFile(), file);
    for (const [alt, loaded] of info.images) assert(loaded && alt, "Missing figure " + alt);
    assert(info.images.length >= 20);
    await page.locator('.toc [href="#p11"]').click();
    await page.locator("#p11 .shot").click();
    assert(await page.locator("#viewer").isVisible());
    await page.keyboard.press("Escape");
    assert(!await page.locator("#viewer").isVisible());
    await page.locator("#next").click();
    assert.equal(await page.locator("#goto").inputValue(), "p12");
    await page.locator("#prev").click();
    assert.equal(await page.locator("#goto").inputValue(), "p11");
    await page.selectOption("#goto", "p23");
    assert.equal(new URL(page.url()).hash, "#p23");

    for (const width of [375, 768, 1280]) {
      await page.setViewportSize({width, height: 860});
      const wide = await page.evaluate(() => [...document.querySelectorAll("html, .sheet, .tool, td, th, pre")]
        .filter(el => el.scrollWidth > el.clientWidth + 1)
        .map(el => [el.closest(".sheet")?.id, el.tagName, el.textContent.slice(0, 45)]));
      assert.deepEqual(wide, [], "Horizontal overflow at " + width + ": " + JSON.stringify(wide));
    }
    await page.emulateMedia({media: "print"});
    const overflow = await page.evaluate(() => [...document.querySelectorAll(".sheet")].filter(s => {
      const foot = s.querySelector(".foot").getBoundingClientRect();
      return foot.bottom > s.getBoundingClientRect().bottom - 18 ||
        s.querySelector(".content").getBoundingClientRect().bottom > foot.top;
    }).map(s => s.id));
    assert.deepEqual(overflow, [], "Print overflow: " + overflow.join(", "));
    assert.deepEqual(errors, []);
    console.log("PASS: offline links, " + info.images.length + " figures, navigation, zoom, mobile and A4 layout");
    if (process.argv.includes("--pdf")) {
      // Keep the in-document page links, not machine-specific absolute file URLs.
      await page.evaluate(() => document.querySelectorAll('a:not([href^="#"])')
        .forEach(a => a.removeAttribute("href")));
      const data = await page.pdf({ printBackground: true, preferCSSPageSize: true, outline: true, tagged: true });
      assert(!data.includes("file:///"), "Local file URL in PDF");
      fs.mkdirSync(path.dirname(pdf), {recursive: true});
      fs.writeFileSync(pdf, data);
      console.log("Saved " + pdf);
    }
  } finally {
    await browser.close();
  }
}
verify().catch(err => { console.error(err); process.exitCode = 1; });
