// Optional browser smoke test. Run after build_evidence.py with Playwright installed.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL, fileURLToPath } = require("node:url");
const fs = require("node:fs");

async function verify() {
  const file = path.resolve(process.argv[2] || path.join(__dirname,"../docs/抓包复核.html"));
  const browser = await chromium.launch({headless: true});
  const screenshots = process.argv[3];
  if (screenshots) fs.mkdirSync(screenshots, {recursive:true});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:945},locale:"zh-CN"});
    const errors = [];
    page.on("pageerror", e=>errors.push(e.message));
    page.on("request", req=>{ if (!req.url().startsWith("file:")) errors.push(req.url()) });
    await page.goto(pathToFileURL(file).href);
    await page.waitForSelector("#signals tr.pick", {timeout:5000});
    assert.equal(await page.locator("nav a").count(),14);
    const capture = async name=>{
      if (screenshots) await page.screenshot({path:path.join(screenshots,name+".png"),fullPage:true});
    };
    const noOverflow = async()=>{
      const excess=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
      assert(excess<=1,"Horizontal overflow: "+excess+" px");
    };
    for(let i=1;i<=14;i++) {
      const id=String(i).padStart(2,"0");
      await page.click('nav a[href="#'+id+'"]');
      await page.waitForFunction(n=>document.getElementById("title").textContent.startsWith(n),id);
      const target=new URL(await page.locator("#raw").getAttribute("href"),page.url());
      assert(fs.statSync(fileURLToPath(target)).size>256);
      const rows=page.locator("#signals tr.pick");
      const n=await rows.count();
      assert(n>0);
      await page.fill("#search","no-such-transaction");
      assert.equal(await rows.count(),0);
      await page.click("#reset");
      assert.equal(await rows.count(),n);
      await page.locator("#detail button.button").click();
      assert(await rows.count()<=n);
      await page.click("#reset");
      if (i===1) {
        await page.locator("#detail .jump").first().click();
        assert.match(await page.locator("#detail h2").innerText(), /401/);
        await capture("digest");
      }
      if (i===3) {
        await rows.filter({hasText:"INVITE"}).first().click();
        assert.match(await page.locator("#detail").innerText(), /sendrecv/);
        await capture("invite");
      }
      await noOverflow();
      await page.click('[data-tab="media"]');
      await noOverflow();
      if (![1,11].includes(i)) {
        const streams=page.locator("#media-table tr.pick");
        await streams.last().click();
        assert.match(await page.inputValue("#filter"),/^rtp\.ssrc == 0x/);
        await page.locator("#media-detail .jump").first().click();
        assert(await page.locator("#sip").isVisible());
        assert.match(await page.locator("#detail").innerText(), /SDP|端点/);
      }
      await page.click('[data-tab="paths"]');
      await noOverflow();
      for(const link of await page.locator("audio").evaluateAll(xs=>xs.map(x=>x.src)))
        assert(fs.statSync(fileURLToPath(link)).size>44);
      if(i===12)await capture("nat");
      if(i===14)await capture("loss");
    }
    await page.setViewportSize({width:390,height:850});
    await page.selectOption("#mobile","3");
    await page.waitForFunction(()=>document.getElementById("title").textContent.startsWith("04"));
    for(const tab of ["sip","media","paths"]){
      await page.click('[data-tab="'+tab+'"]');
      await noOverflow();
      if(tab==="sip")await capture("mobile");
    }
    assert.deepEqual(errors,[]);
    console.log("PASS: 14 local files, transaction links, filters, media-to-SDP links, WAV paths and mobile width");
  } finally {
    await browser.close();
  }
}
verify().catch(e=>{console.error(e);process.exitCode=1});
