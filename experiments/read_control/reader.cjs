// Drive the local reader and the throwaway callback demo. The route hooks only
// delay real responses, delay one control, or interrupt a status check.
"use strict";
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const fs=require("node:fs");
const path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE||"playwright-core");
if(!process.argv[2])throw Error("Supply a fresh output directory");
const out=path.resolve(process.argv[2]);
const python=path.resolve(process.argv[3]||".venv/Scripts/python.exe");
fs.mkdirSync(out);
const app=spawn(python,["-I","-B","-X","utf8",path.resolve(__dirname,"try.py"),"--no-open"],
  {windowsHide:true,cwd:out,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const lines=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={checks:[],screens:[],events:[],errors:[],complete:false};
const wide={width:1280,height:850},narrow={width:360,height:780};
const marker=/ORCHID-728|榆木|雨后的工坊|印章草图/;
let browser,url,page;
function check(test,value){
  report.checks.push({test,passed:!!value});
  assert.ok(value,test);
}
async function command(input){
  app.stdin.write(input+"\n");
  for(;;){
    const {done,value}=await lines.next();
    if(done)throw Error("No callback receipt");
    if(!value.startsWith("{"))continue;
    JSON.parse(value);
    report.events.push(input);
    break;
  }
}
async function open(viewport=wide){
  const view=await browser.newPage({viewport,locale:"zh-CN"});
  view.setDefaultTimeout(15000);
  view.on("pageerror",e=>report.errors.push(e.name));
  await view.route("**/*",r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort());
  await view.goto(url);
  await view.locator("#read-open:enabled").waitFor();
  return view;
}
async function visible(view=page){
  await view.locator("#result").getByText(marker).first().waitFor();
}
async function clear(test,view=page){
  const state=await view.evaluate(()=>({
    text:document.body.textContent + [...document.querySelectorAll("input,textarea,option")].map(el=>el.value).join(""),
    details:document.querySelector("#detail").open,
    old:[...document.querySelectorAll("#topics>*,#result>*,#body>*,#workspace-compose")].length
  }));
  check(test,!marker.test(state.text) && !state.details && !state.old);
}
async function blocked(test,view=page){
  await view.locator("#read-stop").waitFor({timeout:4000});
  await view.locator("#read-manage").waitFor({timeout:4000});
  await clear(test,view);
}
async function snap(name,view=page){
  await view.screenshot({path:path.join(out,name+".png")});
  const entry=await view.evaluate(()=>({
    width:innerWidth,height:innerHeight,button:document.querySelector("#read-open").innerText,
    state:(document.querySelector("dialog[open]")||document.querySelector("#read-stop:not([hidden])")
      ||document.querySelector("main")).innerText,
    fits:document.documentElement.scrollWidth<=innerWidth &&
      [...document.querySelectorAll("dialog[open],#result,#read-stop")].every(
        e=>!e.clientWidth || e.scrollWidth<=e.clientWidth+1)
  }));
  report.screens.push({name,...entry});
  console.log(name);
  check(name+" fits",entry.fits);
  return entry.state;
}
async function press(id,view=page){
  await view.locator("#"+id).press("Enter");
}
async function choose(view=page,index=1){
  const panel=view.locator("#read-panel");
  if(!await panel.isVisible())await press("read-open",view);
  await panel.waitFor();
  const target=view.locator("#read-target");
  await target.selectOption({index});
}
async function close(view=page){
  await view.keyboard.press("Escape");
  await view.locator("#read-panel").waitFor({state:"hidden"});
}
async function restore(view=page){
  await press("read-resume",view);
  await press("read-confirm",view);
  await view.locator("#read-notice").getByText(/已恢复|仍有其他限制/).waitFor();
}
function pauseRoute(name,after){
  const started=Promise.withResolvers(),hold=Promise.withResolvers(),ended=Promise.withResolvers();
  const timeout=setTimeout(()=>started.reject(Error("No "+name+" request")),15000);
  const handler=async route=>{
    if(route.request().postDataJSON()?.name!==name || handler.used)return route.fallback();
    handler.used=true;
    const response=after?await route.fetch():undefined;
    clearTimeout(timeout);started.resolve(response);
    await hold.promise;
    const result=response||await route.fetch();
    await route.fulfill({response:result});
    ended.resolve(result.status());
  };
  return {handler,started:started.promise,release:()=>{hold.resolve();return ended.promise;}};
}
async function drive(){
  url=(await lines.next()).value;
  if(!/^http:\/\/127\.0\.0\.1:\d+\/(?:\?progress=1)?#[-\w]+$/.test(url))throw Error("Expected local URL");
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  report.browser=browser.version();
  page=await open();
  await visible();
  await snap("01-allowed");
  await choose();
  check("before the next prompt",await page.locator("#read-turn").innerText()==="下一轮不读");
  check("states external limit",(await snap("02-scopes")).includes("无法收回"));
  await close();
  check("keyboard focus returns",await page.locator("#read-open").evaluate(el=>el===document.activeElement));

  const artifact=await open(narrow);
  await artifact.locator(".work-open").filter({hasText:"雨后的工坊"}).click();
  await artifact.getByRole("button",{name:"查看产物",exact:true}).first().click();
  await artifact.getByRole("button",{name:"查看快照文字"}).click();
  await artifact.locator(".work-snapshot").waitFor();
  check("real snapshot before denial",(await snap("02-snapshot",artifact)).includes("外圈双线"));

  // The response is allowed at issue time. Deliver it after the callback has
  // blocked the page, then verify the old response cannot populate the DOM.
  const stale=pauseRoute("recall",true);
  await page.route("**/api",stale.handler);
  await page.locator("#query").fill("ORCHID-728");
  await press("plain");
  check("late response really contains source",(await (await stale.started).text()).includes("ORCHID-728"));
  await command("deny");
  const started=Date.now();
  await blocked("callback clears search and map");
  report.visibleDelayMs=Date.now()-started;
  await stale.release();
  await page.waitForTimeout(200);
  await clear("delayed search cannot repopulate");
  await blocked("callback closes the old snapshot",artifact);
  await artifact.close();
  await snap("03-turn");
  const second=await open(narrow);
  await blocked("new page shares restriction",second);
  await snap("04-mobile",second);
  await command("stop");
  await visible(second);
  await visible();
  await choose(second);
  await press("read-turn",second);
  await blocked("pending next turn",second);
  check("pending timing stated",(await snap("05-pending",second)).includes("下一轮结束"));
  await command("ask");
  await second.locator("#read-heading").waitFor();
  await second.locator("#read-open").getByText(/本轮不读/).waitFor();
  await blocked("pending applies to next turn");
  await command("stop");
  await visible();
  await close(second);
  await command("ask");
  await choose();
  await page.locator("#read-turn").getByText("本轮不读").waitFor();
  await press("read-turn");
  await blocked("active turn manual pause");
  await command("stop");
  await visible();
  await close();
  await choose();
  await press("read-session");
  await blocked("manual session");
  await command("ask");await command("stop");
  await page.reload();
  await blocked("session survives a turn and reload");
  await choose();
  await press("read-resume");
  check("confirmation defaults to cancel",await page.locator("#read-cancel").evaluate(e=>e===document.activeElement));
  await press("read-cancel");
  await clear("cancel does not restore");
  // Same session, a later user turn. Its checkpoint alone must invalidate
  // a stale resume even when no new read restriction has been issued.
  const checkpoint=pauseRoute("read_control",false);
  await page.route("**/api",checkpoint.handler);
  await press("read-resume");await press("read-confirm");
  await checkpoint.started;
  await command("ask");
  check("later turn invalidates old confirmation",await checkpoint.release()===400);
  await page.locator("#read-notice").getByText(/未能应用/).waitFor();
  await clear("same-session insertion cannot resume");
  await command("stop");
  await page.reload();
  await blocked("session after inserted turn");
  await choose();
  await press("read-resume");
  await snap("06-restore");

  // Interleave a new binding restriction between confirmation and actual
  // delivery. No retry may silently convert the stale resume into a new one.
  await choose(second,0);
  const conflict=pauseRoute("read_control",false);
  await page.route("**/api",conflict.handler);
  await press("read-confirm");
  await conflict.started;
  await press("read-session",second);
  await second.locator("#read-open").getByText(/整个绑定暂停/).waitFor();
  check("stale resume rejected by server",await conflict.release()===400);
  await page.locator("#read-notice").getByText(/未能应用/).waitFor();
  await clear("stale resume leaves session blocked");
  await snap("07-conflict");
  await restore(second);
  await second.locator("#read-open").getByText(/本会话不读/).waitFor();
  await clear("binding restore preserves session",second);
  await close(second);
  await second.close();

  await command("restrict");
  await page.reload();
  await blocked("session still blocked after narrowing");
  await choose();
  await restore();
  await close();
  await page.locator("#result>*").first().waitFor();
  check("resume cannot expand source permissions",!marker.test(await page.locator("body").textContent()));
  check("no sources distinguished from read pause",(await page.locator("#read-open").innerText()).includes("无授权来源"));
  await snap("08-restricted");
  await command("all");
  await visible();
  await command("session");await command("stop");
  await blocked("spoken session restriction");
  await command("resume");
  await visible();
  // Headless Chromium does not reliably hide or freeze a background tab.
  // Simulate only the visibility signal. The server permission change and
  // the reader's HTTP requests remain real. Navigation below is native.
  await page.evaluate(()=>{
    window.resumeChecks=[];
    document.addEventListener("visibilitychange",()=>{
      const main=document.querySelector("main");
      window.resumeChecks.push({hidden:document.hidden,shown:!!main.offsetWidth &&
        getComputedStyle(main).visibility==="visible"});
    });
    Object.defineProperty(document,"hidden",{value:true,configurable:true});
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await command("deny");
  await page.evaluate(()=>{
    delete document.hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await blocked("denial during simulated background interval");
  report.resumeChecks=await page.evaluate(()=>window.resumeChecks);
  check("simulated visibility changes mask old data before display",report.resumeChecks.length>=2 &&
    report.resumeChecks.every(evt=>!evt.shown));
  await command("stop");
  await visible();
  await page.goto(new URL("/reader.css",url).href);
  await command("deny");
  await page.goBack();
  await blocked("back navigation rechecks permission");
  await command("stop");
  await visible();

  // The server applies a manual resume, but the browser never receives the
  // success message. A new denial must win without replaying that command.
  await command("session");await command("stop");
  await blocked("session before lost confirmation");
  await choose();
  let resumes=0;
  const lost=async route=>{
    if(route.request().postDataJSON()?.name!=="read_control")return route.fallback();
    resumes++;
    const reply=await route.fetch();
    report.lostResumeStatus=reply.status();
    return route.abort();
  };
  await page.route("**/api",lost);
  await press("read-resume");await press("read-confirm");
  await page.locator("#read-retry").waitFor();
  await clear("lost confirmation fails closed");
  await command("deny");
  await press("read-retry");
  await blocked("retry reads state without repeating lost confirmation");
  check("lost confirmation applied exactly once",resumes===1 && report.lostResumeStatus===200);
  await page.unroute("**/api",lost);
  await command("stop");
  await visible();
  const drop=route=>route.request().postDataJSON()?.name==="read_status"?route.abort():route.fallback();
  await page.route("**/api",drop);
  await page.locator("#read-retry").waitFor();
  await clear("unknown state removes records");
  await snap("09-uncertain");
  await command("deny");
  await page.unroute("**/api",drop);
  await press("read-retry");
  await blocked("retry sees newer denial");
  await command("stop");
  await visible();
  await snap("10-restored");
  check("no page error",report.errors.length===0);
  report.complete=true;
}
drive().catch(async error=>{
  report.failure=error.message.replace(/\/#[-\w]+/g,"/#...");
  console.error(report.failure);
  if(page && !page.isClosed())await snap("failure").catch(()=>{});
  process.exitCode=1;
}).finally(async()=>{
  if(browser)await browser.close();
  app.stdin.end("quit\n");
  report.exitCode=(await stopped)[0];
  if(report.exitCode!==0)process.exitCode=1;
  fs.writeFileSync(path.join(out,"reader.json"),JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log(report.checks.length+" checks, complete="+report.complete);
});
