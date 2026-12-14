"use strict";
// Browser actions only. No DOM changes, hidden state injection, or network outside the loopback reader.
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const fs=require("node:fs");
const path=require("node:path");
const {createInterface}=require("node:readline");
const {chromium}=require(process.env.PLAYWRIGHT_CORE || "playwright-core");
if(!process.argv[2])throw Error("Supply a new output directory");
const out=path.resolve(process.argv[2]);
const python=path.resolve(process.argv[3]||".venv/Scripts/python.exe");
const src=process.argv[4]&&path.resolve(process.argv[4]);
fs.mkdirSync(out);process.chdir(out);
const app=spawn(python,["-B","-I","-X","utf8",path.join(__dirname,"try.py"),"--no-open",
    ...(src?["--src",src]:[])],{windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const lines=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={views:[],checks:[],timings:[],requests:[],errors:[],complete:false};
const boot=Date.now();
const desktop={width:1280,height:850},phone={width:360,height:780};
const question="我现在做的符合一开始的构想吗？";
const named="白露展陈架是否符合最初的构想？";
const subject="第一次值夜班的人不用问人就能独立找对寄存的画筒";
const corrected="只有四人独自找对画筒";
const other="六位观众全都说对了笔名";
const scope="云岬读书会";
const original="以后给云岬读书会起标题时";
const prompt="给云岬的读书会想几个标题。";
let page,browser;
const button=(name,root=page)=>root.getByRole("button",{name,exact:true});
const record=(test,value)=>{
  report.checks.push({test,passed:Boolean(value)});
  if(!value)console.log("FAILED",test);
};
async function change(cmd) {
  app.stdin.write(cmd+"\n");
  const line=await lines.next();
  if(line.done||JSON.parse(line.value).command!==cmd)throw Error("No command receipt");
}
async function snap(name) {
  const result=await page.evaluate(()=>{
    const node=document.querySelector("dialog[open]")||document.querySelector("article")||document.body;
    function shown(n) {
      const r=n.getBoundingClientRect();
      for(let a=n.parentElement;a;a=a.parentElement){
        if(!/(?:auto|scroll|hidden)/.test(getComputedStyle(a).overflowY))continue;
        const bounds=a.getBoundingClientRect();
        if(r.top<bounds.top-0.5||r.bottom>bounds.bottom+0.5)return false;
      }
      return !!r.width&&!!r.height&&r.left>=-0.5&&r.top>=-0.5&&r.right<=innerWidth+0.5&&r.bottom<=innerHeight+0.5;
    }
    const all=[...node.querySelectorAll("button:not([hidden]),summary,input:not([hidden]),select")];
    const controls=all.filter(shown).map(n=>n.innerText||n.id);
    const visible=[...node.querySelectorAll("h2,h3,p,blockquote,strong")].filter(shown).map(n=>n.innerText);
    return {text:node.innerText,visible,controls,count:controls.length,totalControls:all.filter(n=>n.getClientRects().length).length,
      width:innerWidth,height:innerHeight,scrollY,focus:document.activeElement.id||document.activeElement.tagName,
      fits:document.documentElement.scrollWidth<=innerWidth&&node.scrollWidth<=node.clientWidth+1};
  });
  report.views.push({name,...result});record(name+" fits",result.fits);
  await page.screenshot({path:name+".png"});
  console.log(name,result.count+"/"+result.totalControls);
  return result;
}
function sent(name) {
  return page.waitForResponse(r=>r.url().endsWith("/api")&&r.request().postDataJSON()?.name===name);
}
async function ask(text,label) {
  const input=page.locator("#query");
  await input.fill(text);
  const started=Date.now(), reply=sent("recall");
  await input.press("Enter");
  await (await reply).finished();
  await page.waitForFunction(()=>document.querySelector("#result")?.childElementCount &&
    !/正在/.test(document.querySelector("#status").textContent));
  report.timings.push({label,ms:Date.now()-started});
  return snap(label);
}
async function openPrefs(){
  const panel=page.locator("#read-panel");
  if(!(await panel.isVisible()))await page.locator("#read-open").click();
  await panel.waitFor();
  const summary=page.locator("#preference-panel summary");
  await summary.waitFor();
  if(!await page.locator("#preference-panel[open]").count()){
    const reply=sent("preference_list");
    await summary.focus();
    await page.keyboard.press("Enter");
    await (await reply).finished();
  }
  await page.waitForFunction(()=>!/核对中/.test(document.querySelector("#preference-status").textContent));
}
async function preview(text,name) {
  const query=page.locator("#preference-query");
  await query.fill(text);
  const reply=sent("preference_list");
  await query.press("Enter");
  await (await reply).finished();
  await page.waitForFunction(()=>!/核对中/.test(document.querySelector("#preference-status").textContent));
  await page.locator("#preference-status").scrollIntoViewIfNeeded();
  const failed=await page.locator("#preference-status").filter({hasText:"无法核对"}).count();
  record(name+" immediate response",!failed);
  if(failed) {
    await snap(name+"-unavailable");
    const retry=sent("preference_list");
    await page.locator("#preference-check").click();
    await (await retry).finished();
    await page.waitForFunction(()=>!/核对中/.test(document.querySelector("#preference-status").textContent));
  }
  return snap(name);
}
async function confirm(action) {
  await button(action).click();
  const send=button("确认更正");
  await send.waitFor();
  const reply=sent("preference_correct");
  await send.click();
  const response=await reply;
  record("owner accepted "+action,response.ok());
  await page.locator("#read-notice").filter({hasText:"偏好已更正"}).waitFor();
  await openPrefs();
}
async function inspect(row,name) {
  const open=button("查看原话",row);
  await open.focus();await page.keyboard.press("Enter");
  const dialog=page.locator("#detail[open]");
  await dialog.waitFor();
  const evidence=await snap(name);
  record(name+" evidence and author",evidence.text.includes(corrected)&&evidence.text.includes("本人"));
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"detached"});
  record(name+" keyboard returns",await open.evaluate(e=>document.activeElement===e));
}
async function journey(size,prefix) {
  await page.setViewportSize(size);
  const first=await ask(question,prefix+"-choose");
  const choices=page.locator(".trace-candidate");
  record(prefix+" two actual choices",(await choices.count())===2&&first.text.includes(subject)&&first.text.includes("笔名"));
  const choice=choices.filter({hasText:subject}).first();
  const select=button("以此为起点",choice);
  await select.focus();await page.keyboard.press("Enter");
  await page.locator(".trace-point").first().waitFor();
  const chosen=await snap(prefix+"-chosen");
  record(prefix+" both requirements",(await page.locator(".trace-point").count())>=2&&chosen.text.includes("画筒不会被拿走两次"));
  record(prefix+" correct work",chosen.text.includes(corrected)&&!chosen.text.includes(other));
  const why=await ask("那为什么？",prefix+"-why");
  const focus=page.locator(".trace-followup");
  record(prefix+" reason focused",await focus.filter({hasText:"粉笔字"}).count()&&why.text.includes("挂签")&&!why.text.includes(other));
  const later=await ask("后来有更正吗？",prefix+"-later");
  record(prefix+" correction focused",await focus.filter({hasText:corrected}).count()&&later.text.includes("另两人跟着我走")&&!later.text.includes(other));
  const revised=page.locator(".trace-row",{hasText:corrected}).first();
  await inspect(revised,prefix+"-original");
  const switched=await ask(named,prefix+"-new-topic");
  record(prefix+" new subject",switched.text.includes(other)&&!switched.text.includes("寄存")&&!switched.text.includes("画筒"));
}
async function drive() {
  let url;
  while(!url) {
    const line=await lines.next();
    if(line.done)throw Error("Reader did not start");
    if(/^http:\/\/127\.0\.0\.1:\d+\/#[-\w]+$/.test(line.value))url=line.value;
  }
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  report.browser=browser.version();
  page=await browser.newPage({viewport:desktop,locale:"zh-CN"});
  page.setDefaultTimeout(12000);
  page.on("pageerror",e=>report.errors.push(e.name));
  page.on("response",response=>{
    if(!response.url().endsWith("/api"))return;
    const call=response.request().postDataJSON()?.name;
    const event={ms:Date.now()-boot,call,status:response.status()};
    report.requests.push(event);
    if(call?.startsWith("preference"))response.json().then(data=>{
      event.result=data.status;
      event.count=data.items?.length;
    }).catch(()=>{event.result="unreadable";});
  });
  await page.route("**/*",route=>new URL(route.request().url()).origin===new URL(url).origin?route.continue():route.abort());
  await page.goto(url);
  await page.locator("#result > *").first().waitFor();
  await snap("00-home");
  await journey(desktop,"01-wide");
  await openPrefs();
  const wide=await preview(prompt,"02-match");
  record("preview has scope and original",wide.text.includes(original)&&wide.text.includes("相关 · 独立思考"));
  const unrelated=await preview("给海岬的读书会想几个标题。","03-unrelated");
  record("unrelated scope",unrelated.text.includes("按普通问题处理")&&!unrelated.text.includes("相关 · "));
  await page.keyboard.press("Escape");
  await page.reload();
  await page.locator("#result > *").first().waitFor();
  await journey(phone,"04-phone");
  await openPrefs();
  const phoneMatch=await preview(prompt,"05-phone-match");
  record("phone preview",phoneMatch.text.includes("相关 · 独立思考"));
  await confirm("取消这条偏好");
  const cleared=await preview(prompt,"06-cleared");
  record("clear takes effect",cleared.text.includes("按普通问题处理")&&cleared.text.includes("已取消"));
  await confirm("恢复原话");
  const restored=await preview(prompt,"07-restored");
  record("restored source",restored.text.includes(original)&&restored.text.includes("相关 · 独立思考"));
  await change("without-pref");
  await page.waitForFunction(()=>!document.body.textContent.includes("以后给云岬读书会起标题时"));
  await openPrefs();
  const empty=await preview(prompt,"08-pref-restricted");
  record("hidden preference not actionable",!empty.text.includes(original)&&empty.text.includes("没有可核对的偏好")&&
      !await page.locator("#preference-rows button").count());
  await page.keyboard.press("Escape");
  await change("all");
  await page.waitForFunction(()=>document.querySelector("#read-open").innerText.includes("可读"));
  await page.locator("#result > *").first().waitFor();
  await openPrefs();
  await page.locator("#preference-rows blockquote").first().waitFor();
  await snap("09-returned");
  await page.keyboard.press("Escape");
  await ask("白露寄存架符合一开始的构想吗？","10-chosen-again");
  const row=page.locator(".trace-row",{hasText:corrected}).first();
  await button("查看原话",row).click();
  await page.locator("#detail[open]").waitFor();
  await change("restrict");
  await page.waitForFunction(()=>document.querySelector("#read-open").innerText.includes("无授权来源"));
  await snap("11-revoked");
  const remaining=await page.locator("body").textContent();
  record("revoked visible and hidden text",!remaining.includes(corrected)&&!remaining.includes(original)&&!remaining.includes(other));
  await change("all");
  await page.waitForFunction(()=>document.querySelector("#read-open").innerText.includes("可读"));
  await page.locator("#result > *").first().waitFor();
  await page.setViewportSize(desktop);
  record("fresh query after restore",(await ask(named,"12-new-query")).text.includes(other));
  record("no page error",!report.errors.length);
  report.complete=true;
}
drive().catch(async error=>{
  report.failure=error.message.slice(0,600).replace(/\/#[-\w]+/g,"/#...");
  console.error(report.failure);
  if(page&&!page.isClosed())await snap("failure").catch(()=>{});
  process.exitCode=1;
}).finally(async()=>{
  if(browser)await browser.close();
  app.stdin.end("quit\n");report.exitCode=(await stopped)[0];
  fs.writeFileSync("reader.json",JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log(report.checks.filter(c=>c.passed).length+"/"+report.checks.length);
  if(report.exitCode!==0||report.checks.some(c=>!c.passed))process.exitCode=1;
});
