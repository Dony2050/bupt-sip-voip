// Optional browser smoke test. Run after build_evidence.py with Playwright installed.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL, fileURLToPath } = require("node:url");
const fs = require("node:fs");
const {execFileSync} = require("node:child_process");

function compareFrames(file, expression, expected, label) {
  const result = execFileSync(process.env.TSHARK || "tshark", [
    "-n","-r",file,"-Y",expression,"-T","fields","-e","frame.number"
  ], {encoding:"utf8", timeout:60000});
  const actual=result.trim().split(/\s+/).filter(Boolean).map(Number);
  assert.deepEqual(actual,expected,label+" filter selected different frames");
}

async function verify() {
  const args = process.argv.slice(2).filter(x=>x!=="--tshark");
  const checkFilters=process.argv.includes("--tshark");
  let matched=0,observations=0;
  const file = path.resolve(args[0] || path.join(__dirname,"../docs/抓包复核.html"));
  const browser = await chromium.launch({headless: true});
  const screenshots = args[1];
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
    const data = JSON.parse(await page.locator("#data").textContent());
    const files = Object.values(data.captures);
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
        const item=files[i-1];
        assert.equal(await streams.count(),item.streams.length);
        for(let j=0;j<item.streams.length;j++) {
          await streams.nth(j).click();
          const f=await page.inputValue("#filter");
          const id=item.streams[j].ssrc.toString(16).padStart(8,"0").toUpperCase();
          assert(f.includes("rtp.ssrc == 0x"+id) && f.includes("udp.payload[8:4] == "+id.match(/../g).join(":")));
          if(checkFilters) {
            const frames=Object.values(data.timeline.files)[i-1].tracks[j].map(row=>row[0]);
            compareFrames(fileURLToPath(target),f,frames,id);
            matched++;observations+=frames.length;
          }
        }
        assert.equal(await page.locator(".track-line").count(),await streams.count());
        assert.equal(await page.locator(".track-line[aria-pressed=true]").count(),1);
        assert.match(await page.locator("#rtp-header").innerText(),/^#\d+.*序号.*时间戳.*载荷/);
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
    if(checkFilters) {
      assert.equal(matched,files.reduce((n,s)=>n+s.streams.length,0));
      assert.equal(observations,files.reduce((n,s)=>n+s.rtpPackets,0));
      console.log("PASS: TShark matched "+matched+" displayed filters to "+observations+" RTP observations by frame number");
    }
    const focusTrack = async (index, user, kind) => {
      const item=files[index-1], n=item.streams.findIndex(s=>s.user===user && s.kind===kind);
      const rows=Object.values(data.timeline.files)[index-1].tracks[n];
      const id=String(index).padStart(2,"0");
      await page.goto(pathToFileURL(file).href+"#"+id+"/media/"+user+"/"+kind);
      await page.waitForFunction(id=>document.getElementById("title").textContent.startsWith(id),id);
      await page.locator("#rtp-seek").waitFor({state:"visible",timeout:5000});
      assert.equal(await page.locator(".track-line").nth(n).getAttribute("aria-pressed"),"true");
      let pos=1;
      for(let j=2;j<rows.length;j++) if(rows[j][1]-rows[j-1][1]>rows[pos][1]-rows[pos-1][1])pos=j;
      const [a,b]=[rows[pos-1],rows[pos]];
      const out=page.locator("#rtp-header");
      assert((await out.innerText()).startsWith("#"+b[0]+"　"));
      const text=await page.locator(".time-readout").innerText();
      assert(text.includes(((b[1]-a[1])/1000).toFixed(3)+" ms"));
      assert(text.includes("序号 "+a[2]+" → "+b[2]));
      if((a[2]+1)%65536===b[2]) assert(text.includes("前后序号连续"));
      else if(item.streams[n].internalGaps>0) assert(text.includes("缺少 "));
      await page.getByText("上一包",{exact:true}).click();
      assert((await out.innerText()).startsWith("#"+a[0]+"　"));
      await page.getByText("定位此包",{exact:true}).click();
      assert.equal(await page.inputValue("#filter"),"frame.number == "+a[0]);
      await page.locator("#rtp-seek").press("ArrowRight");
      assert((await out.innerText()).startsWith("#"+b[0]+"　"));
      await page.getByText("定位最长间隔",{exact:true}).click();
      assert.equal(await page.inputValue("#filter"),"frame.number >= "+a[0]+" && frame.number <= "+b[0]);
      await page.getByText("下一包",{exact:true}).click();
      await page.locator("#rtp-seek").press("End");
      assert((await out.innerText()).startsWith("#"+rows[rows.length-1][0]+"　"));
      assert(await page.getByText("下一包",{exact:true}).isDisabled());
      await page.locator("#rtp-seek").press("Home");
      assert((await out.innerText()).startsWith("#"+rows[0][0]+"　"));
      assert(await page.getByText("上一包",{exact:true}).isDisabled());
      await page.getByText("定位最长间隔",{exact:true}).click();
      await noOverflow();
    };
    await focusTrack(14,"3002","audio");
    await focusTrack(9,"3002","video");
    await page.evaluate(()=>window.scrollTo(0,0));
    if(screenshots) {
      await page.screenshot({path:path.join(screenshots,"pause.png")});
      await page.locator("#timeline .track-wrap").screenshot({path:path.join(screenshots,"tracks.png")});
      await page.setViewportSize({width:778,height:950});
      await page.locator("#timeline").screenshot({path:path.join(screenshots,"inspector.png")});
      await page.setViewportSize({width:1440,height:945});
    }
    await page.locator("#timeline .jump").first().click();
    assert(await page.locator("#sip").isVisible());
    assert.match(await page.locator("#detail").innerText(),/INVITE/);
    await page.setViewportSize({width:390,height:850});
    await focusTrack(14,"3002","video");
    await capture("mobile-interval");
    await page.locator(".track-line").first().click();
    assert.equal(await page.locator(".track-line").first().getAttribute("aria-pressed"),"true");
    await noOverflow();
    await page.selectOption("#mobile","3");
    await page.waitForFunction(()=>document.getElementById("title").textContent.startsWith("04"));
    for(const tab of ["sip","media","paths"]){
      await page.click('[data-tab="'+tab+'"]');
      await noOverflow();
      if(tab==="sip")await capture("mobile");
    }
    assert.deepEqual(errors,[]);
    console.log("PASS: 14 local files, transaction links, filters, media-to-SDP links, WAVs, RTP timing, frame filters and mobile width");
  } finally {
    await browser.close();
  }
}
verify().catch(e=>{console.error(e);process.exitCode=1});
