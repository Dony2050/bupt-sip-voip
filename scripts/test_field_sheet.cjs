// Check the blank classroom worksheet, using an existing lab capture as a file input.
// Nothing is sent to a server. Downloads are inspected before closing the browser.
const {chromium} = require("playwright");
const {createHash} = require("node:crypto");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const {pathToFileURL} = require("node:url");
const root = path.join(__dirname,"..");
const proof = process.argv[2];

async function check() {
  const browser = await chromium.launch({headless:true});
  const errors = [];
  try {
    const page = await browser.newPage({acceptDownloads:true,viewport:{width:1250,height:960}});
    page.on("request",req=>{if(!req.url().startsWith("file:")) errors.push(req.url())});
    page.on("pageerror",e=>errors.push(e.message));
    const dest = pathToFileURL(path.join(root,"docs/现场记录表.html")).href;
    await page.goto(dest);
    const download = async()=>{
      const pending = page.waitForEvent("download");
      await page.click("#save");
      const result = await pending;
      assert.match(result.suggestedFilename(),/^现场复验-\d+Z\.md$/);
      return fs.readFileSync(await result.path(),"utf8");
    };
    const text = page.locator("textarea");
    assert.equal(await text.count(),16);
    const empty = async()=>assert.ok((await text.evaluateAll(list=>list.map(t=>t.value))).every(s=>s===""));
    await empty();
    const original = fs.readFileSync(path.join(root,"docs/现场记录表.md"),"utf8");
    const lines = await page.locator(".test").evaluateAll(rows=>rows.map(row=>
      [row.querySelector("strong").innerText,row.querySelector("p").innerText]));
    assert.equal(lines.length,9);
    for(const [step,guide] of lines) assert.ok(original.includes("| "+step+" | "+guide+" | |"));
    const render = async(name)=>{
      if(!proof) return;
      await page.pdf({path:path.join(proof,name+".pdf"),preferCSSPageSize:true,printBackground:true});
      await page.screenshot({path:path.join(proof,name+".png"),fullPage:true});
    };
    await render("blank");
    assert.equal(((await download()).match(/    未填写/g)||[]).length,20);
    const file = path.resolve(root,"captures/network/14_loss_receiver.pcapng");
    const sha = createHash("sha256").update(fs.readFileSync(file)).digest("hex");
    await page.locator("#file2").setInputFiles(file);
    await page.waitForFunction(sha=>document.querySelectorAll("output")[2].textContent.includes(sha),sha);
    const observed = "本地界面测试，非现场实测\n#756 <仅验证文本> | 第二行";
    await page.locator(".test textarea").nth(7).fill(observed);
    await page.locator("#details textarea").first().fill("本地界面测试");
    await render("filled");
    const saved = await download();
    assert.ok(saved.includes("14_loss_receiver.pcapng") && saved.includes(sha));
    assert.ok(!saved.includes(root) && saved.includes("    #756 <仅验证文本> | 第二行"));
    // A replacement that cannot be read must not leave the old digest behind.
    await page.evaluate(()=>Object.defineProperty(crypto,"subtle",{value:null}));
    await page.locator("#file2").setInputFiles(file);
    await page.waitForFunction(()=>document.querySelectorAll("output")[2].textContent.startsWith("未计算"));
    const missing = await download();
    assert.ok(!missing.includes(sha) && !missing.includes("14_loss_receiver.pcapng"));
    await page.reload();
    await empty();
    assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0);
    await page.setViewportSize({width:375,height:812});
    await page.locator("#file0").setInputFiles(file);
    await page.waitForFunction(sha=>document.querySelectorAll("output")[0].textContent.includes(sha),sha);
    if(proof) await page.screenshot({path:path.join(proof,"mobile.png"),fullPage:true});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.getByRole("button",{name:"移除主叫程序"}).click();
    assert.ok(!(await download()).includes(sha));
    assert.deepEqual(errors,[]);
    console.log("PASS: blank form, nine tasks, local SHA-256, failed replacement, clear, download, reload, mobile width and no network requests");
  } finally {
    await browser.close();
  }
}
check().catch(e=>{console.error(e);process.exitCode=1;});
