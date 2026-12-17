// Offline observation, using only the ordinary reader and the demo terminal controls.
// The selected pair is specified by this test, never supplied to the reader as a hint.
"use strict";
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const fs=require("node:fs");
const path=require("node:path");
const {createInterface}=require("node:readline");
const {createHash}=require("node:crypto");
const {chromium}=require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const demo=path.resolve(__dirname,"demo.py");
const python=process.argv[3]?path.resolve(process.argv[3]):path.resolve(__dirname,"../../.venv",
  process.platform==="win32"?"Scripts/python.exe":"bin/python");
if(!process.argv[2])throw Error("Supply a new output directory");
const target=path.resolve(process.argv[2]);
fs.mkdirSync(target);process.chdir(target);
const app=spawn(python,["-B","-I","-X","utf8",demo,"--no-browser"],
  {windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const output=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={views:[],checks:[],errors:[],complete:false};
const question="现在做出来的东西，是否符合我最初的构想？";
const trial="我在码头旁观了五名新手尝试校准潮位尺，断网且没人提示，五人都独自完成了校准。";
const wood="小木作周六班",music="黎明乐团复选";
let browser,page;
const button=(name,root=page)=>root.getByRole("button",{name,exact:true});
const dialog=()=>page.getByRole("dialog");
const result=()=>page.locator("#result");
const check=(name,value)=>{
  report.checks.push({name,passed:Boolean(value)});
  assert.ok(value,name);
};
async function open(command=""){
  if(page)await page.close();
  if(command)app.stdin.write(command+"\n");
  let url;
  for(;;){
    const {value,done}=await output.next();
    if(done)throw Error("Demo closed before sending a new address");
    if(/^http:\/\/127\.0\.0\.1:\d+\/#[\w-]+$/.test(value)){url=value;break;}
  }
  page=await browser.newPage({viewport:{width:1280,height:850},locale:"zh-CN",acceptDownloads:true});
  page.setDefaultTimeout(30000);
  await page.route("**/*",route=>new URL(route.request().url()).origin===new URL(url).origin
    ?route.continue():route.abort());
  page.on("pageerror",error=>report.errors.push(error.name));
  await page.goto(url);
  await result().locator(":scope > *").first().waitFor();
}
async function capture(name){
  const root=await dialog().isVisible()?dialog():page.getByRole("main");
  const text=await root.innerText();
  report.views.push({name,text});
  await page.screenshot({path:name+".png",fullPage:true});
  check(name+" fits",await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  console.log(name);
  return text;
}
async function search(query){
  const field=page.getByRole("textbox",{name:"检索当前项目"});
  await field.fill(query);
  await field.press("Enter");
}
async function selectWork(title){
  const item=button("选择 "+title);
  await page.locator(".work-line").first().waitFor();
  for(let i=0;i<10 && !(await item.count());i++){
    const next=result().getByRole("button",{name:/继续查看/});
    if(!await next.count())break;
    await next.click();
  }
  await item.focus();
  await page.keyboard.press("Space");
}
async function verifyPair(name){
  await page.locator(".work-column").nth(1).waitFor();
  const text=await capture(name);
  check(name+" both reasons",text.includes("全程在旁边提示") && text.includes("亲手装出能坐的成品")
    && text.includes("帘子后面不打拍子") && text.includes("独立守住节奏"));
  check(name+" anchors",await page.locator(".work-anchor").count()===2);
  check(name+" no raw artifact ids",!/[0-9a-f]{40}|\.(?:txt|pdf)\b/i.test(text));
}
async function exercise(){
  browser=await chromium.launch({headless:true,downloadsPath:path.join(target,"downloads"),
    args:["--disable-background-networking","--disable-component-update"]});
  report.browser=browser.version();
  await open();
  const home=await capture("01-home");
  check("overview",home.includes("潮位尺") && home.includes("首次来站的人") && home.includes("工作全貌"));
  await page.getByLabel("所有月份").selectOption("2026-03");
  check("month",await page.locator(".work-line").count()===1 &&
    (await page.locator(".work-line").innerText()).includes("潮位尺"));
  await page.getByLabel("所有阶段").selectOption("最初目标");
  await page.getByLabel("所有来源").selectOption({label:"ChatGPT"});
  await capture("01-filter");
  await button("清除筛选").click();
  check("clear filters",await page.locator(".work-line").count()>1);
  await page.setViewportSize({width:360,height:760});
  await capture("02-narrow");
  await page.locator("#skip").focus();
  await page.keyboard.press("Enter");
  check("skip to question",await page.locator("#query").evaluate(n=>document.activeElement===n));
  await search(question);
  await page.locator(".work-judgment").waitFor();
  const noTrial=await capture("03-no-trial");
  check("same goal, no outcome",noTrial.includes("校准潮位尺") && noTrial.includes("照片")
    && noTrial.includes("尚未找到") && !noTrial.includes("摊主注册页"));
  await page.setViewportSize({width:1280,height:850});
  const mine=await capture("04-goal");
  check("other voices withheld",!mine.includes("站长说") && !mine.includes("建议宣布"));
  await button("另看他人与 AI 的说法").click();
  await page.locator(".work-others").waitFor();
  const other=await capture("04-others");
  check("explicit, separate voices",other.includes("站长说") && other.includes("建议宣布"));
  await button("收起他人与 AI 的说法").click();
  await page.locator(".work-judgment").waitFor();
  await button("查看原话",page.locator(".work-evidence[data-role=goal]").first()).click();
  await dialog().waitFor();
  const source=await capture("05-source");
  check("goal original",source.includes("首次来站的人") && source.includes("本人 · 原话"));
  await page.keyboard.press("Escape");
  await button("添加发言").click();
  await page.getByLabel("工作名称").fill("潮位尺");
  await page.getByLabel("你的发言").fill(trial);
  await capture("06-note");
  await button("保存并重查").click();
  await page.locator(".work-evidence[data-role=support]").waitFor();
  await capture("07-added");
  await search(question);
  await page.locator(".work-judgment").waitFor();
  const received=await capture("08-recheck");
  check("same question changed evidence",received.includes("找到实际完成的记录") &&
    received.includes("五人都独自完成了校准") && !received.includes("摊主注册页"));
  await button("仅查原话").click();
  await button("回到刚才的工作").waitFor();
  await capture("09-plain");
  await button("回到刚才的工作").click();
  await page.locator(".work-evidence[data-role=support]").waitFor();
  await page.locator("#query").fill("今天带新人校对，是要帮他成功，还是要独立考核？");
  await button("对读工作").click();
  await page.locator(".work-line").first().waitFor();
  check("no automatic pair",await page.locator(".work-column").count()===0);
  await page.getByLabel("浏览方式").selectOption("questions");
  await capture("10-questions");
  await selectWork(wood);
  await page.getByText("已选 "+wood,{exact:true}).waitFor();
  await capture("11-selected");
  await selectWork(music);
  await verifyPair("12-pair");
  await page.setViewportSize({width:360,height:760});
  await capture("13-narrow-pair");
  const first=page.locator(".work-column").first();
  await button("查看原话",first.locator(".work-anchor")).click();
  await dialog().waitFor();
  check("pair original",(await capture("14-pair-source")).includes("亲手装出能坐的成品"));
  await page.keyboard.press("Escape");
  await verifyPair("15-return");
  await page.setViewportSize({width:1280,height:850});
  await button("查看产物",first).click();
  await dialog().waitFor();
  const work=await capture("16-artifact");
  check("snapshot available",work.includes("周六课单.txt") && work.includes("保存工作快照"));
  await button("查看快照文字",dialog()).click();
  await page.locator(".work-snapshot").waitFor();
  check("inline preview",(await capture("16-preview")).includes("老师陪学员对照样品检查"));
  const downloaded=page.waitForEvent("download");
  await dialog().getByRole("button",{name:/保存工作快照/}).click();
  const file=await downloaded, bytes=fs.readFileSync(await file.path());
  report.snapshot_sha256=createHash("sha256").update(bytes).digest("hex");
  check("snapshot content",bytes.toString("utf8").includes("老师陪学员对照样品检查"));
  await file.delete();
  await button("关闭",dialog()).click();
  await verifyPair("17-return");
  await page.locator("#query").fill("这两次工作为什么给的提示不同？");
  await button("用上面的问题追问这两项").click();
  await verifyPair("18-followup");
  check("both reasons first",await page.locator(".work-column .work-timeline > :first-child.work-match[data-role=approach]").count()===2);
  await page.locator("#query").fill("当时各自的实测结果是什么？");
  await button("用上面的问题追问这两项").click();
  await verifyPair("18-results");
  check("both results first",await page.locator(".work-column .work-timeline > :first-child.work-match[data-role=result]").count()===2);
  await button("换一份 "+music).click();
  await page.getByText("已选 "+wood,{exact:true}).waitFor();
  await selectWork("海岛标本册");
  await page.locator(".work-column").nth(1).waitFor();
  const swapped=await capture("18-swap");
  check("changed one endpoint",swapped.includes(wood) && swapped.includes("海岛标本册") && !swapped.includes(music));
  await button("换一份 海岛标本册").click();
  await page.getByText("已选 "+wood,{exact:true}).waitFor();
  await selectWork(music);
  await verifyPair("18-back");
  await button("确认联系").click();
  await button("撤销确认").waitFor();
  await capture("19-confirmed");
  await open("r");
  await button("已确认联系").click();
  await page.locator(".work-link").waitFor();
  const links=await capture("20-reopened");
  check("confirmed across reopen",links.includes(wood) && links.includes(music));
  await page.locator(".work-link").click();
  await button("撤销确认").waitFor();
  await verifyPair("21-resumed");
  await button("撤销确认").click();
  await button("确认联系").waitFor();
  const corrected="做第一把凳子时，我决定先做一次示范，因为有些人希望试着自己装完。";
  const anchor=page.locator(".work-column").filter({has:page.getByRole("heading",{name:wood,exact:true})}).locator(".work-anchor");
  await button("查看原话",anchor).click();
  await dialog().waitFor();
  page.once("dialog",d=>d.accept(corrected));
  await button("更正",dialog()).click();
  await anchor.getByText(corrected,{exact:true}).waitFor();
  const edited=await capture("21-edited");
  check("same pair after correction",edited.includes(music) && !edited.includes("全程在旁边提示"));
  await button("查看原话",anchor).click();
  await dialog().waitFor();
  const versions=await capture("21-editions");
  check("original preserved",versions.includes(corrected) && versions.includes("全程在旁边提示"));
  await button("撤销上次变更",dialog()).click();
  await anchor.getByText(/全程在旁边提示/).waitFor();
  await verifyPair("21-undo");
  await button("已确认联系").click();
  await page.getByText(/还没有能在当前范围内查看的联系/).waitFor();
  await capture("22-withdrawn");
  await page.getByLabel("查看此日期的历史状态").fill("2099-12-31");
  await page.locator(".work-line").first().waitFor();
  await search(question);
  await page.locator(".work-judgment").waitFor();
  await button("查看原话",page.locator(".work-evidence[data-role=approach]").first()).click();
  await dialog().waitFor();
  await capture("23-history");
  check("past is read only",await button("更正").count()===0 && !(await page.locator("#workspace-note").isVisible()));
  await page.keyboard.press("Escape");
  await page.getByLabel("查看此日期的历史状态").fill("");
  await page.locator(".work-line").first().waitFor();
  await search("这次从零重新想，别沿用旧安排。"+question);
  await page.getByText("本次未读取记忆。",{exact:true}).waitFor();
  const off=await capture("24-off");
  check("no remembered response",![wood,music,"潮位尺","校准","集市招贴"].some(s=>off.includes(s)));
  await open("t");
  const disabled=await capture("25-legacy");
  check("legacy topics retained",!disabled.includes("工作全貌") && disabled.includes("主题"));
  await open("t");
  check("restored route",(await capture("26-restored")).includes("工作全貌"));
  check("no page errors",report.errors.length===0);
  report.complete=true;
}
exercise().catch(async error=>{
  if(page && !page.isClosed())await capture("failure").catch(()=>{});
  report.failure=error.message.replace(/\/#[\w-]+/g,"/#...");
  console.error(report.failure);process.exitCode=1;
}).finally(async()=>{
  try{if(browser)await browser.close();}
  finally{
    app.stdin.end("q\n");
    report.exitCode=(await stopped)[0];
    if(report.exitCode!==0)process.exitCode=1;
    fs.writeFileSync("reader.json",JSON.stringify(report,null,2)+"\n",{flag:"wx"});
    console.log(report.checks.length+" checks, "+report.views.length+" screens, complete="+report.complete);
  }
});
