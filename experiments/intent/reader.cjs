// Observe the ordinary browser in a throwaway project. No hidden answer or API calls.
"use strict";
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const fs=require("node:fs");
const path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE || "playwright-core");
if(!process.argv[2])throw Error("Supply a new output directory");
const out=path.resolve(process.argv[2]);
const python=path.resolve(process.argv[3]||".venv/Scripts/python.exe");
fs.mkdirSync(out);process.chdir(out);
const app=spawn(python,["-B","-I","-X","utf8",path.resolve(__dirname,"demo.py"),"--no-browser"],
                {windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const lines=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={views:[],checks:[],errors:[],complete:false};
const question="现在做出来的东西，是否符合我最初的构想？";
const key="自己选的全是下个月能播的";
const extra="那次有五个人把月份看错了";
let page,browser;
const button=(name,scope=page)=>scope.getByRole("button",{name,exact:true});
const dialog=()=>page.getByRole("dialog");
const timeline=()=>page.locator(".work-timeline");
const item=phrase=>timeline().locator(".work-evidence",{hasText:phrase}).first();
const control=()=>page.locator(".work-judgment");
function check(name,value){
  report.checks.push({name,passed:Boolean(value)});
  assert.ok(value,name);
}
async function open(cmd=""){
  if(page)await page.close();
  if(cmd)app.stdin.write(cmd+"\n");
  let url;
  for(;;){
    const {done,value}=await lines.next();
    if(done)throw Error("Demo exited before the new address");
    if(/^http:\/\/127\.0\.0\.1:\d+\/#[-\w]+$/.test(value)){url=value;break;}
  }
  page=await browser.newPage({viewport:{width:1280,height:850},locale:"zh-CN"});
  page.setDefaultTimeout(45000);
  page.on("pageerror",e=>report.errors.push(e.name));
  await page.route("**/*",r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort());
  await page.goto(url);
  await page.locator("#result > *").first().waitFor();
}
async function snap(name){
  const root=await dialog().isVisible()?dialog():page.getByRole("main");
  const text=await root.innerText();
  const metrics=await page.evaluate(()=>({
    width:innerWidth,height:innerHeight,scrollY,
    fits:document.documentElement.scrollWidth<=innerWidth
  }));
  report.views.push({name,text,...metrics});
  check(name+" no overflow",metrics.fits);
  await page.screenshot({path:name+".png",fullPage:true});
  console.log(name);
  return text;
}
async function search(text=question){
  await page.locator("#query").fill(text);
  await page.locator("#query").press("Enter");
}
async function checkMain(name){
  const goal=timeline().locator("[data-role=goal]").first();
  const trial=timeline().locator("[data-role=support]").first();
  await goal.waitFor();
  await trial.waitFor();
  const text=await snap(name);
  check(name+" goal and observed trial",text.includes("自己挑到下个月能播") && text.includes(key));
  check(name+" no unrelated failure or other task",!text.includes("放弃了报名") && !text.includes("值班同学"));
  check(name+" suggestions withheld",!text.includes("我建议排名") && !text.includes(extra));
  for(const [key,node] of [["goal",goal],["trial",trial]]){
    const rect=await node.locator(".work-words p").first().boundingBox();
    report.views.at(-1)[key]=rect;
    check(name+" "+key+" in first viewport",rect && rect.y>=0 && rect.y+rect.height<=page.viewportSize().height);
  }
  await page.screenshot({path:name+"-first.png"});
}
async function adjust(name,scope){
  await button(name,scope).click();
  await page.locator(".intent-notice").waitFor();
  await control().waitFor();
}
async function findCandidate(phrase,category){
  const review=page.locator(".intent-review");
  await control().getByRole("button",{name:/核对线索|找遗漏的记录/}).click();
  await review.locator(":scope > p").waitFor();
  const candidate=review.locator(".intent-candidate",{hasText:phrase}).first();
  if(!await candidate.isVisible()){
    const group=review.locator(".intent-subset").filter({hasText:category});
    await group.locator("summary").click();
    await group.locator(".intent-candidate").first().waitFor();
    for(let i=0;i<12 && !await candidate.isVisible();i++){
      const more=group.getByRole("button",{name:/^再看 /});
      if(!await more.count())break;
      await more.click();
    }
  }
  await candidate.waitFor();
  return candidate;
}
async function exercise(){
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  report.browser=browser.version();
  await open();
  const home=await snap("01-home");
  check("goal in overview",home.includes("自己挑到下个月能播"));
  await page.getByLabel("浏览方式").selectOption("early");
  const expanded=await snap("01-by-date");
  check("contained source available when browsing by date",
    !home.includes("周四的回音") && expanded.includes("周四的回音"));
  await button("清除筛选").click();
  await search();
  await checkMain("02-review");
  const initial=await control().innerText();
  const initialHeadline=await control().locator("p").first().innerText();
  const mainText=await timeline().innerText();
  check("source names",mainText.includes("周四的回音") && mainText.includes("会后记"));
  check("method and reason",mainText.includes("月份图章") && mainText.includes("没有插座"));
  check("proposal comes before the later method",mainText.includes("待尝试的做法") &&
    mainText.includes("架上一盏小灯") && mainText.indexOf("架上一盏小灯")<mainText.indexOf("月份图章"));
  await button("查看原话",item("月份图章")).click();
  const original=await snapDialog("03-method");
  check("method original",original.includes("没有插座") && original.includes("那场雨"));
  await page.keyboard.press("Escape");
  await page.setViewportSize({width:360,height:780});
  await search();
  await checkMain("04-narrow");
  const first=item(key);
  await button("查看原话",first).focus();
  await page.keyboard.press("Enter");
  const trial=await snapDialog("05-trial");
  check("trial original",trial.includes("周四的回音") && trial.includes(key));
  await page.keyboard.press("Escape");
  check("returns to same control",await button("查看原话",first).evaluate(b=>document.activeElement===b));
  await first.locator(".intent-why > summary").focus();
  await page.keyboard.press("Enter");
  await snap("06-why");
  await adjust("移出这件工作",first);
  const excluded=await snap("07-excluded");
  check("trial removed and judgment changed",!excluded.includes(key) && await control().innerText()!==initial);
  await open("r");
  await search();
  await control().waitFor();
  check("excluded across reopen",!(await snap("08-reopened")).includes(key));
  const back=await findCandidate(key,"已移出");
  await snap("09-outside");
  await adjust("撤销归属调整",back);
  await item(key).waitFor();
  check("reset restores automatic membership",await control().innerText()===initial);
  let clue=await findCandidate(extra,"从其他记录补入");
  await snap("10-clue");
  check("preview cannot change assessment",await control().innerText()===initial);
  if(await button("忽略",clue).isVisible()){
    await adjust("忽略",clue);
    const hidden=await snap("10-ignore");
    check("ignoring does not alter the assessment",!hidden.includes(extra) &&
      await control().locator("p").first().innerText()===initialHeadline);
    await button("撤销本次调整").click();
    await page.getByText(/已撤销归属调整/).waitFor();
    clue=await findCandidate(extra,"从其他记录补入");
  }
  await button("查看原话",clue).click();
  check("clue original",(await snapDialog("11-clue-origin")).includes("晚上的消息"));
  await page.keyboard.press("Escape");
  await adjust("算入这件工作",clue);
  await item(extra).waitFor();
  const accepted=await snap("12-added");
  check("both records after selection",accepted.includes(key) && accepted.includes(extra));
  await button("撤销本次调整").click();
  await page.getByText(/已撤销归属调整/).waitFor();
  check("undo restores same main evidence",!(await snap("13-undo")).includes(extra) && await control().innerText()===initial);
  await button("查看原话",item("月份图章")).click();
  await dialog().waitFor();
  const correction="我决定给种子信封盖月份图章，因为盖章后遇水也清楚。";
  page.once("dialog",d=>d.accept(correction));
  await button("更正",dialog()).click();
  await item(correction).waitFor();
  await snap("14-edited");
  await button("查看原话",item(correction)).click();
  const edited=await snapDialog("15-original");
  check("original after edit",edited.includes("没有插座") && edited.includes(correction));
  await button("撤销上次变更",dialog()).click();
  await page.getByText(/已撤销上次变更/).waitFor();
  const reverted=await snap("16-reverted");
  check("edit reversed",reverted.includes("被雨淋到也能看") && !reverted.includes(correction));
  await page.getByLabel("查看此日期的历史状态").fill("2099-12-31");
  await page.locator(".work-line").first().waitFor();
  await search();
  await control().waitFor();
  await button("查看原话",item(key)).click();
  await snapDialog("17-read-only");
  check("no history edits",!await page.locator(".intent-change").count() && !await button("更正").count());
  await page.keyboard.press("Escape");
  await page.getByLabel("查看此日期的历史状态").fill("");
  await page.locator(".work-line").first().waitFor();
  await search("这次从零重新想，别沿用旧安排。"+question);
  await page.getByText("本次未读取记忆。",{exact:true}).waitFor();
  const off=await snap("18-read-off");
  check("no stale work",!off.includes("种子") && !off.includes("会后记") && !off.includes("合唱团"));
  await open("t");
  check("legacy works",!(await snap("19-legacy")).includes("工作全貌"));
  await open("t");
  await page.locator(".work-open").filter({hasText:"自己挑到下个月能播"}).first().click();
  await checkMain("20-selected");
  await button("另看他人与 AI 的说法").click();
  await page.locator(".work-others").waitFor();
  check("assistant suggestions separate",(await snap("21-others")).includes("我建议排名") &&
    !(await timeline().innerText()).includes("我建议排名"));
  await button("收起他人与 AI 的说法").click();
  await control().waitFor();
  await button("添加发言").click();
  await page.getByLabel("工作名称").fill("桥边采访");
  const addition="实测周五管理员不在。头一次来换种子的八人里有七人把收获月份当成播种月份，选错了。";
  await page.getByLabel("你的发言").fill(addition);
  await button("保存并重查").click();
  await page.locator("#status").getByText(/已添加发言|已保存/).waitFor();
  const after=await snap("22-fresh-title");
  check("new distinct title keeps the goal and exposes both trials",after.includes(key) &&
    after.includes("自己挑到下个月能播") && after.includes("七人把收获月份") && after.includes("桥边采访"));
  await search();
  await control().waitFor();
  const again=await snap("23-requery");
  check("new trial on requery",again.includes(key) && again.includes("七人把收获月份"));
  await button("添加发言").click();
  await dialog().waitFor();
  check("no mandatory title",!(await page.getByLabel("工作名称").inputValue()) &&
    !await page.getByLabel("工作名称").evaluate(node=>node.required));
  await page.getByLabel("你的发言").fill("我决定在侧窗贴一张蓝色卡片，因为玻璃太透明。");
  await button("保存并重查").click();
  await page.locator("#status").getByText(/已添加发言|已保存/).waitFor();
  const supplemental=await snap("24-no-title");
  check("unrelated note does not change selected goal",supplemental.includes(key) && !supplemental.includes("蓝色卡片"));
  await button("工作全貌").click();
  await page.locator(".work-open").filter({hasText:"蓝色卡片"}).first().waitFor();
  check("untitled note accessible separately",(await snap("25-unrelated")).includes("蓝色卡片"));
  check("revert keeps earlier context",reverted.includes("没有插座"));
  check("no page errors",report.errors.length===0);
  report.complete=true;
}
async function snapDialog(name){await dialog().waitFor();return snap(name);}
exercise().catch(async e=>{
  if(page && !page.isClosed())await snap("failure").catch(()=>{});
  report.failure=e.message.replace(/\/#[\w-]+/g,"/#...");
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
