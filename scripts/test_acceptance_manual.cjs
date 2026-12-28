// Run with Node, Playwright and Chromium. Pass --pdf to refresh the printable guide.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { fileURLToPath, pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "..");
const html = path.join(root, "docs", "现场验收操作手册.html");
const pdf = path.join(root, "output", "pdf", "现场验收操作手册.pdf");
const refresh = process.argv.includes("--pdf");
const ids = ["call","video","controls","echo","contacts","chat","lan","p2p","campus","ice","diagnostics","packets"];

async function verify() {
  const browser = await chromium.launch({headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1280, height: 800}, locale: "zh-CN"});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("requestfailed", r => errors.push(r.url()));
    page.on("request", r => { if (!r.url().startsWith("file:")) errors.push(r.url()); });
    const url = pathToFileURL(html).href;
    await page.goto(url);
    await page.evaluate(() => document.fonts.ready);
    assert.deepEqual(await page.locator("article").evaluateAll(all => all.map(a => a.id)), ids);
    assert.deepEqual(await page.locator("nav a").evaluateAll(all => all.map(a => a.hash.slice(1))), ids);
    assert.equal(await page.locator(".sheet").count(), 6);
    const first = page.locator("#call");
    assert.deepEqual(await first.locator(".prep code").allTextContents(), ["BUPT-SipPhone.app", "BUPT-SipPhone.exe"]);
    assert.doesNotMatch(await first.innerText(), /\.command|\.bat|解压/);
    assert.equal(await first.locator(".shot").first().getAttribute("data-img"), "choose");
    assert.match(await first.locator("li").first().innerText(), /本地双端.*3002/);

    for (const link of await page.locator('a[href]:not([href^="#"])').evaluateAll(all => all.map(a => a.href))) {
      const file = fileURLToPath(link);
      if (!refresh || file !== pdf) assert(fs.statSync(file).isFile(), file);
    }
    const shots = await page.locator(".shot").evaluateAll(all => Promise.all(all.map(async button => {
      const picture = button.querySelector("image");
      const image = new Image();
      image.src = picture.getAttribute("href");
      await image.decode();
      const w = picture.width.baseVal.value, h = picture.height.baseVal.value;
      const {x,y,width,height} = button.querySelector("svg").viewBox.baseVal;
      const frames = [...button.querySelectorAll('rect[stroke="#e34419"]')].map(rect => {
        const [a,b,c,d] = ["x","y","width","height"].map(attr => Number(rect.getAttribute(attr)));
        return c > 0 && d > 0 && a >= x && b >= y && a+c <= x+width && b+d <= y+height;
      });
      return {
        name: button.getAttribute("aria-label"), file: image.src,
        valid: image.naturalWidth >= w && image.naturalWidth*h === image.naturalHeight*w &&
          x >= 0 && y >= 0 && x+width <= w && y+height <= h && frames.length > 0 && frames.every(Boolean)
      };
    })));
    assert.equal(shots.length, ids.length*3);
    for (const shot of shots) assert(shot.valid && shot.name, "Invalid screenshot or highlight: " + shot.name);

    async function checkTopic(id) {
      await page.locator("#" + id + ".active").waitFor({timeout: 2500});
      assert.equal(await page.locator("article:visible").count(), 1);
      assert.equal(await page.locator("nav [aria-current]").getAttribute("href"), "#"+id);
      assert.equal(await page.inputValue("#goto"), id);
      assert.equal(await page.locator("article:visible li .shot:visible").count(), 3);
    }
    await checkTopic("call");
    for (const id of ids) {
      await page.locator('nav a[href="#' + id + '"]').click();
      await checkTopic(id);
      for (const shot of await page.locator("#" + id + " .shot").all()) {
        await shot.click();
        assert(await page.locator("#viewer").isVisible());
        assert.equal(await page.locator("#context image").first().getAttribute("href"),
          await shot.locator("image").getAttribute("href"));
        await page.keyboard.press("Escape");
        assert(!await page.locator("#viewer").isVisible());
      }
    }
    await page.click("#next");
    await checkTopic("call");
    await page.keyboard.press("ArrowRight");
    await checkTopic("video");
    await page.click("#prev");
    await checkTopic("call");
    for (const [bookmark, id] of [["p02","call"], ["p11","p2p"], ["p12","p2p"], ["p18","ice"]]) {
      await page.goto(url + "#" + bookmark);
      await checkTopic(id);
    }

    for (const width of [320, 390, 768, 900, 1280]) {
      await page.setViewportSize({width, height: 800});
      for (const id of ids) {
        if (width <= 860) await page.selectOption("#goto", id);
        else await page.locator('nav a[href="#' + id + '"]').click();
        await checkTopic(id);
        const overflow = await page.evaluate(() => [...document.querySelectorAll(
          "html, nav, .bar, article.active, article.active li, article.active p, .pager")]
          .filter(el => el.clientWidth > 0 && el.scrollWidth > el.clientWidth+1)
          .map(el => el.tagName + " " + el.textContent.slice(0,32)));
        assert.deepEqual(overflow, [], id + " overflow at " + width);
      }
    }

    await page.emulateMedia({media: "print"});
    assert.equal(await page.locator("article:visible").count(), ids.length);
    const overflow = await page.evaluate(() => [...document.querySelectorAll("article")].filter(topic => {
      const rect = topic.getBoundingClientRect();
      const finish = topic.querySelector(".finish").getBoundingClientRect();
      return finish.bottom > rect.bottom || topic.scrollWidth > topic.clientWidth + 1 ||
        [...topic.querySelectorAll("li")].some(row => {
          const box = row.getBoundingClientRect();
          return [...row.children].some(el => {
            const r = el.getBoundingClientRect();
            return r.bottom > box.bottom + 1 || r.top < box.top - 1;
          });
        });
    }).map(topic => topic.id));
    assert.deepEqual(overflow, [], "A4 overflow: " + overflow.join(", "));
    assert.deepEqual(errors, []);
    console.log("PASS: 12 actions, 36 annotated screenshots, zoom, old bookmarks, offline navigation, 5 widths and A4 layout");
    if (refresh) {
      // Keep the exported copy portable. The offline viewer is named in the text.
      await page.evaluate(() => document.querySelectorAll("a").forEach(a => a.removeAttribute("href")));
      const data = await page.pdf({printBackground: true, preferCSSPageSize: true, outline: true, tagged: true});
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
