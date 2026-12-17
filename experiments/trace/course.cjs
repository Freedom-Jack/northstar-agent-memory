"use strict";
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const fs=require("node:fs");
const path=require("node:path");
const {createInterface}=require("node:readline");
// Local browser replay. Only the synthetic host callbacks are simulated.
const {chromium}=require(process.env.PLAYWRIGHT_CORE || "playwright-core");
if(!process.argv[2])throw Error("Supply a fresh output directory");
const out=path.resolve(process.argv[2]);
const python=path.resolve(process.argv[3]||".venv/Scripts/python.exe");
const prior=process.argv[4] && path.resolve(process.argv[4]);
fs.mkdirSync(out);process.chdir(out);
const app=spawn(python,["-B","-I","-X","utf8",path.join(__dirname,"course.py"),
                        ...(prior?["--src",prior]:[])],{windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const lines=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={prior:Boolean(prior),views:[],errors:[],checks:[]};
let browser,page;
function check(test,pass){report.checks.push({test,pass});if(!pass)console.log("FAIL",test)}
async function event(prompt){
  app.stdin.write(prompt+"\n");const ack=await lines.next();if(ack.done)throw Error("no response");
}
async function snap(name){
  const screen=await page.evaluate(()=>{
    const root=document.querySelector("dialog[open]")||document.querySelector("article");
    return {text:root.innerText,scrollY,width:innerWidth,height:innerHeight,fits:document.documentElement.scrollWidth<=innerWidth};
  });
  report.views.push({name,...screen});check(name+" fits",screen.fits);
  await page.screenshot({path:name+".png"});
  console.log(name);return screen.text;
}
async function go(){
  const url=(await lines.next()).value;
  if(!/^http:\/\/127\.0\.0\.1:\d+\//.test(url))throw Error("no URL");
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  page=await browser.newPage({viewport:{width:1280,height:850},locale:"zh-CN"});
  page.on("pageerror",e=>report.errors.push(e.name));
  report.browser=browser.version();
  page.setDefaultTimeout(25000);
  await page.route("**/*",r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort());
  await page.goto(url);
  await page.locator("#result > *").first().waitFor();
  await page.locator("#progress-home").click();
  await page.locator(".run-list button strong",{hasText:"口述录音"}).click();
  await page.locator(".run-answer").waitFor();
  const view=await snap("01-main");
  check("latest answer",view.includes("我已对照录音复核"));
  check("no offer",await page.locator(".run-next").count()===0);
  check("assistant owner",view.includes("助手提出的计划"));
  check("plan steps",await page.locator(".course-steps li").count()>=3);
  check("next work",view.includes("展览目录"));
  if(prior){report.complete=true;return;}
  await page.getByRole("button",{name:"核对计划原话"}).click();
  await page.locator("#detail[open]").waitFor();
  const quote=await snap("02-plan");
  check("plan verified",quote.includes("先整理口述录音")&&quote.includes("助手"));
  await page.keyboard.press("Escape");
  await page.setViewportSize({width:360,height:780});
  await page.locator("#title").scrollIntoViewIfNeeded();
  await snap("03-phone");
  await page.locator(".course-steps button").first().click();
  await page.locator("#detail[open]").waitFor();
  await snap("04-proof");
  await page.keyboard.press("Escape");
  async function switchTo(name,key){
    await page.getByRole("button",{name:"切换会话"}).click();
    await page.locator(".run-list button strong",{hasText:name}).click();
    await page.locator(".run-answer").waitFor();
    return snap(key);
  }
  await switchTo("明确限定","04a-limit");
  check("limited",await page.locator(".course-next").count()===0);
  const interview=await switchTo("技术面试","04a-interview");
  check("working time",interview.includes("剩余 3 分钟") && interview.includes("已用 3 分钟"));
  check("interview gap",interview.includes("架构") && interview.includes("评估") && interview.includes("故障处理"));
  check("no conflicting coaching",!interview.includes("未见本人尝试") && interview.includes("我先回答架构"));
  const broader=await switchTo("等待独立项","04b-return");
  check("broaden",broader.includes("之后回补") && await page.locator(".course-next").count()===1);
  if(await page.locator(".course-return").count()){
    await page.locator(".course-return button").click();
    await page.locator("#detail[open]").waitFor();
    await snap("04b-proof");
    await page.keyboard.press("Escape");
  }
  const doc=await switchTo("说明卡","04c-doc");
  check("named plan",doc.includes("核对计划原件"));
  if(doc.includes("核对计划原件")){
    await page.getByRole("button",{name:"核对计划原件"}).click();
    await page.locator("#detail[open]").waitFor();
    await page.getByRole("button",{name:"查看快照文字"}).click();
    await page.locator("#detail").getByText("生成勘误表",{exact:false}).first().waitFor();
    await snap("04c-proof");
    await page.keyboard.press("Escape");
  }
  await switchTo("口述录音","04d-before");
  await page.locator(".course-steps button").first().click();
  await page.locator("#detail[open]").waitFor();
  await event("restrict");
  await page.waitForFunction(()=>document.querySelector("#read-open").textContent.includes("无授权来源"));
  check("revoked",!(await page.locator("body").textContent()).includes("口述录音"));
  await snap("05-revoked");
  await event("all");
  await page.waitForFunction(()=>document.querySelector("#read-open").textContent.includes("可读"));
  await route();
  report.complete=true;
}
async function route(){
  await event("接着上次，为什么要对照录音？");
  await page.locator("#read-open").click();
  await page.locator("#read-route").waitFor();
  const active=await snap("06-route");
  check("route and unchanged",active.includes("按问题回顾") && active.includes("授权范围不变"));
  await event("这次不要读我过去的内容。");
  await page.waitForFunction(()=>document.querySelector("#read-route").textContent.includes("独立思考"));
  const blocked=await snap("07-denial");
  check("turn off first",await page.locator("#vault").isHidden());
  check("independent explains",blocked.includes("独立思考") && blocked.includes("这次提供的内容"));
  await event("请解释线速度和角速度有什么区别。");
  await page.waitForFunction(()=>document.querySelector("#read-route").textContent.includes("普通提问"));
  const normal=await snap("08-normal");
  check("allowed next",normal.includes("普通提问") && !normal.includes("独立思考"));
}
go().catch(async e=>{
  report.error=e.message.slice(0,360).replace(/\/#[-\w]+/g,"/#...");
  console.error(report.error);
  if(page)await snap("error").catch(()=>{});
  process.exitCode=1;
}).finally(async()=>{
  if(browser)await browser.close();
  app.stdin.end("quit\n");
  report.exit=(await stopped)[0];
  fs.writeFileSync("report.json",JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log(report.checks.filter(c=>c.pass).length+"/"+report.checks.length);
  if(report.exit!==0 || report.errors.length || (!prior && report.checks.some(c=>!c.pass)))process.exitCode=1;
});
