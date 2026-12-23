// Optional local Chrome integration test. No connection to a real workspace or external URLs.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const { execFileSync, spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { once } = require("node:events");

async function run() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "studio-ui-"));
  let service, browser;
  try {
    const project = path.join(root, "短片");
    fs.mkdirSync(project);
    fs.writeFileSync(path.join(project, "animation.json"), JSON.stringify({
      title: "示例", fps: 24, duration: 6,
      shots: ["角色跑向前方", "遇到障碍", "角色反应"].map((text,i)=>({text,id:"s"+i,start:i*2}))
    }));
    execFileSync("ffmpeg", ["-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:d=6",
      "-c:v","libx264",path.join(project,"animation_zh.mp4")]);
    service = spawn(".venv/bin/vagent", ["studio","desk",root,"--port","0"],{
      stdio:["ignore","pipe","inherit"],env:{...process.env,VAGENT_EVOLUTION:"rules",VAGENT_CREW_ADAPTER:""}});
    const endpoint = await Promise.race([
      once(service.stdout,"data").then(([d])=>d.toString().match(/http:\/\/127\.0\.0\.1:\d+\//)[0]),
      once(service,"exit").then(()=>{throw Error("Studio exited before startup")})
    ]);
    browser = await chromium.launch({channel:"chrome", headless:true, args:["--disable-background-networking"]});
    const page = await browser.newPage({viewport:{width:1360,height:864}});
    const errors = [];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("response",r=>{if(r.status()>=400 && r.url().endsWith("/api"))errors.push(r.status())});
    await page.route("**/*", r=>r.request().url().startsWith(endpoint)?r.continue():r.abort());
    const click = sel=>page.locator(sel).first().click();
    const status = text=>page.waitForFunction(t=>document.querySelector("#status").textContent.includes(t),text);
    await page.goto(endpoint);
    await page.waitForFunction(()=>document.querySelectorAll(".shot").length===3 && document.querySelector("video").readyState>=2);
    await click("[data-mode=proposal]");
    await click('[data-jump="1"]');
    await click("[data-mode=graph]");
    await click('[data-link="0"]');
    await click('[data-link="2"]');
    await page.locator('.node.chosen[data-index="2"]').waitFor();
    await click("[data-mode=screen]");
    await page.fill("[data-field=frames]","54");
    await page.fill("[data-field=hold]","6");
    await click("#impact");
    await status("需重做 1");
    await click('[data-adopt="1"]');
    await page.waitForFunction(()=>document.querySelector("[data-field=zoom]").value!=="1");
    assert.equal(await page.inputValue("[data-field=frames]"), "54");
    assert.equal(await page.inputValue("[data-field=hold]"), "6");
    await click("#preview");
    await status("重做 1");
    await click("[data-tab=review]");
    await page.fill("#note","确认接触");
    await click("#record");
    await page.locator(".card",{hasText:"确认接触"}).waitFor();
    await click("#ab");
    await page.waitForFunction(()=>document.querySelector("#left")?.readyState>=2);
    await click("#compare");
    await page.locator("#difference .card").waitFor();
    await click("#restore");
    await status("已恢复");
    await click("[data-tab=assets]");
    await click("[data-use]");
    await status("建议复看");
    await click("[data-tab=jobs]");
    await page.selectOption("#task","broll");
    await click("#plan");
    await page.locator("#taskResult",{hasText:"planned"}).waitFor();
    await click("#render");
    await status("144 帧");
    await click("[data-tab=review]");
    await click("#lastCycle");
    await page.locator("#cycleResult",{hasText:"仅规则检查"}).waitFor();
    await page.fill("#brief","让观众看清跑动");
    await click("#evolve");
    await page.locator("#cycleResult",{hasText:"让观众看清跑动"}).waitFor();
    await click("#contactSheet");
    await page.waitForFunction(()=>document.querySelector("#frameSheet img")?.naturalWidth>0);
    await click("#originalCut");
    await page.waitForFunction(()=>document.querySelector("#movie").readyState>=2);
    await click("#handoff");
    await status("保存到");
    await click("#animatic");
    await status("走位示意");
    assert.deepEqual(errors,[]);
    console.log("Studio UI passed");
  } finally {
    if (browser) await browser.close();
    if (service && service.exitCode===null) service.kill("SIGINT");
    fs.rmSync(root,{recursive:true,force:true});
  }
}
run().catch(err=>{console.error(err);process.exitCode=1});
