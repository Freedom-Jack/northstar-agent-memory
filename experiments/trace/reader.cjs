// Local browser exercise. Only visible controls change the selection.
// Run with a fresh output directory, Python executable and optionally a prior src.
"use strict";
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const fs=require("node:fs");
const path=require("node:path");
const {createInterface}=require("node:readline");
const {chromium}=require(process.env.PLAYWRIGHT_CORE || "playwright-core");
if(!process.argv[2])throw Error("Supply a fresh output directory");
const out=path.resolve(process.argv[2]);
const python=path.resolve(process.argv[3]||".venv/Scripts/python.exe");
const prior=process.argv[4] && path.resolve(process.argv[4]);
fs.mkdirSync(out);process.chdir(out);
const app=spawn(python,["-B","-I","-X","utf8",path.join(__dirname,"try.py"),"--no-open",
                        ...(prior?["--src",prior]:[])],{windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const lines=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={prior:Boolean(prior),views:[],checks:[],timings:[],errors:[],complete:false};
const desktop={width:1280,height:850},phone={width:360,height:780};
const question="我现在做的，符合一开始的构想吗";
const named="拼版桌现在做出来的东西，符合最初的构想吗？请分开看两个要求。";
const corrected="只有两人独自";
const other="六人都找到了作者";
let browser,page;
const button=(name,scope=page)=>scope.getByRole("button",{name,exact:true});
function check(test,passed){
  report.checks.push({test,passed:Boolean(passed)});
  if(!passed)console.log("failed check",test);
}
async function change(cmd){
  app.stdin.write(cmd+"\n");
  const reply=await lines.next();
  if(reply.done || JSON.parse(reply.value).command!==cmd)throw Error("No command receipt");
}
async function snap(name){
  const metrics=await page.evaluate(()=>{
    const root=document.querySelector("#detail[open]")||document.querySelector("article");
    const whollyVisible=[...root.querySelectorAll("h2,h3,p,.work-line,.trace-copy")].filter(n=>{
      const r=n.getBoundingClientRect();return !!r.height && r.top>=0 && r.bottom<=innerHeight;
    }).map(n=>n.innerText);
    return {text:root.innerText,whollyVisible,scrollY,width:innerWidth,height:innerHeight,
      fits:document.documentElement.scrollWidth<=innerWidth};
  });
  report.views.push({name,...metrics});
  check(name+" fits",metrics.fits);
  await page.screenshot({path:name+".png"});
  console.log(name);
  return metrics;
}
async function ask(q,label,plain=false){
  const field=page.locator("#query");
  await field.fill(q);
  const done=page.waitForResponse(r=>r.url().endsWith("/api") && r.request().postDataJSON()?.name==="recall");
  const t=Date.now();
  if(plain)await page.locator("#plain").click();
  else await field.press("Enter");
  await done;
  await page.waitForFunction(()=>document.querySelector("#result").childElementCount &&
      !/正在/.test(document.querySelector("#status").textContent));
  report.timings.push({label,ms:Date.now()-t});
  return snap(label);
}
async function pickGoal(){
  if(await page.locator(".trace-point").count())return;
  const pick=page.locator(".trace-candidate",{hasText:"第一张传单"}).first();
  await button("以此为起点",pick).click();
  await page.locator(".trace-point").first().waitFor();
}
async function drive(){
  let url;
  while(!url){
    const line=await lines.next();
    if(line.done)throw Error("No local page");
    if(/^http:\/\/127\.0\.0\.1:\d+\/#[-\w]+$/.test(line.value))url=line.value;
  }
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  report.browser=browser.version();
  page=await browser.newPage({viewport:desktop,locale:"zh-CN"});
  page.setDefaultTimeout(18000);
  page.on("pageerror",e=>report.errors.push(e.name));
  await page.route("**/*",r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort());
  await page.goto(url);
  await page.locator("#result > *").first().waitFor();
  await snap("01-home");
  const generic=await ask(question,"02-no-names");
  check("generic finds goal",generic.text.includes("第一张传单"));
  check("generic result or a way to choose",generic.text.includes(corrected)||generic.text.includes("以此为起点")||
        await page.locator(".work-open",{hasText:"第一张传单"}).count()>0);
  const auto=await ask(named,"03-named");
  check("named finds correction",auto.text.includes(corrected));
  check("named omits unrelated outcome",!auto.text.includes(other));
  check("first screen has correction",auto.whollyVisible.some(s=>s.includes(corrected)));
  check("first screen has second requirement",auto.whollyVisible.some(s=>s.includes("拆版")));
  if(prior){
    const choice=page.locator(".work-open",{hasText:"第一张传单"}).first();
    if(await choice.isVisible()){
      await choice.click();
      await page.locator(".work-timeline").first().waitFor();
      await snap("03-manual");
    }
    check("plain can recover correction",(await ask("拼版桌 更正","04-plain",true)).text.includes(corrected));
    report.complete=true;return;
  }
  await pickGoal();
  const points=page.locator(".trace-point");
  check("separates requirements",await points.count()>=2);
  check("corrected observation distinct", (await points.allInnerTexts()).some(s=>s.includes(corrected)));
  await page.setViewportSize(phone);
  await ask(named,"04-phone");
  await pickGoal();
  const decision=page.locator(".trace-row",{hasText:corrected}).first();
  const inspect=button("查看原话",decision);
  await inspect.focus();
  await page.keyboard.press("Enter");
  const dialog=page.locator("#detail[open]");
  await dialog.waitFor();
  const opened=await snap("05-original");
  check("actual source and speaker",opened.text.includes(corrected)&&opened.text.includes("本人"));
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"detached"});
  check("keyboard returns to reference",await inspect.evaluate(el=>el===document.activeElement));
  await button("改选或缩小范围").click();
  const field=page.getByLabel("筛选原话或来源名称");
  await field.fill("签售摊");
  const pool=page.locator(".trace-list");
  const scoped=await snap("06-other-work");
  check("other records remain reachable",scoped.text.includes(other));
  const different=pool.locator(".trace-candidate",{hasText:"找到作者"}).first();
  await button("以此为起点",different).click();
  await points.first().waitFor();
  const switched=await snap("07-switched");
  check("new focus drops prior outcome",switched.text.includes("作者")&&!switched.text.includes(corrected));
  await button("清除本次选择").click();
  await page.locator(".trace-view").waitFor();
  await pickGoal();
  await page.setViewportSize(desktop);
  await button("改选或缩小范围").click();
  await field.fill("字盘");
  const removable=pool.locator(".trace-candidate").filter({has:button("本次移出")}).first();
  const removedText=await removable.locator("p").innerText();
  await button("本次移出",removable).click();
  await points.first().waitFor();
  const reduced=await snap("08-narrow");
  check("temporarily removed",!(await page.locator(".trace-row").allInnerTexts()).some(s=>s.includes(removedText)));
  await button("改选或缩小范围").click();
  const restore=pool.locator(".trace-candidate",{hasText:removedText}).first();
  await button("撤销本次调整",restore).click();
  await points.first().waitFor();
  check("temporary decision reverses",(await snap("09-undo")).text.includes(removedText));
  await button("查看产物").first().click();
  await dialog.waitFor();
  await button("查看快照文字",dialog).click();
  await dialog.getByText("字盘左侧安放",{exact:false}).first().waitFor();
  check("snapshot retained",(await snap("09-work")).text.includes("背面编号"));
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"detached"});
  const plain=await ask("拼版桌 更正","10-plain",true);
  check("plain plus a return path",plain.text.includes(corrected)&&plain.text.includes("回到刚才的工作"));
  await button("回到刚才的工作").click();
  await points.first().waitFor();
  check("returns to scope",await page.locator("#query").inputValue()===named);
  await inspect.click();
  await dialog.waitFor();
  await change("restrict");
  await page.waitForFunction(()=>document.querySelector("#read-open").innerText.includes("无授权来源"));
  await snap("11-revoked");
  check("revocation clears page and open source",!(await page.locator("body").textContent()).includes(corrected));
  await change("all");
  await page.waitForFunction(()=>document.querySelector("#read-open").innerText.includes("可读"));
  await page.locator("#result > *").first().waitFor();
  await ask(named,"12-reopened");
  check("restored via fresh lookup",await decision.isVisible());
  check("no page error",report.errors.length===0);
  report.complete=true;
}
drive().catch(async e=>{
  report.failure=e.message.slice(0,520).replace(/\/#[-\w]+/g,"/#...");
  console.error(report.failure);
  if(page && !page.isClosed())await snap("failure").catch(()=>{});
  process.exitCode=1;
}).finally(async()=>{
  if(browser)await browser.close();
  app.stdin.end("quit\n");report.exitCode=(await stopped)[0];
  fs.writeFileSync("reader.json",JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log(report.checks.filter(c=>c.passed).length+"/"+report.checks.length);
  if(report.exitCode!==0 || (!prior && report.checks.some(c=>!c.passed)))process.exitCode=1;
});
