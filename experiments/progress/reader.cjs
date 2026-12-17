// Drive the normal local demo. All assertions use rendered text and real clicks.
"use strict";
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const fs=require("node:fs");
const path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE||"playwright-core");
if(!process.argv[2])throw Error("Supply a new output directory");
const out=path.resolve(process.argv[2]);
const python=path.resolve(process.argv[3]||".venv/Scripts/python.exe");
fs.mkdirSync(out);
process.chdir(out);
const app=spawn(python,["-I","-B","-X","utf8",path.resolve(__dirname,"demo.py"),"--no-browser"],
                {windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const lines=createInterface({input:app.stdout})[Symbol.asyncIterator]();
const report={views:[],checks:[],errors:[],complete:false};
let page,browser;
const wide={width:1280,height:850};
const narrow={width:360,height:780};
const button=(name,scope=page)=>scope.getByRole("button",{name,exact:true});
const dialog=()=>page.getByRole("dialog");
const series=()=>page.locator(".run-versions");
const trial=label=>series().getByRole("button",{name:new RegExp("^核对 "+label+" ")});
const text=()=>page.locator("#result").innerText();
function check(name,value){
  report.checks.push({name,passed:Boolean(value)});
  assert.ok(value,name);
}
async function open(command="",viewport=wide){
  if(page)await page.close();
  if(command)app.stdin.write(command+"\n");
  let url;
  for(;;){
    const {done,value}=await lines.next();
    if(done)throw Error("Demo ended before opening the ordinary reader");
    if(/^http:\/\/127\.0\.0\.1:\d+\/(?:\?progress=1)?#[-\w]+$/.test(value)){url=value;break;}
  }
  page=await browser.newPage({viewport,locale:"zh-CN"});
  page.setDefaultTimeout(45000);
  page.on("pageerror",e=>report.errors.push(e.name));
  await page.route("**/*",r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort());
  await page.goto(url);
  await page.locator("#result>*").first().waitFor();
}
async function snap(name,first=false){
  const element=await dialog().isVisible()?dialog():page.locator("main");
  const content=await element.innerText();
  const metrics=await page.evaluate(()=>({
    width:innerWidth,height:innerHeight,scrollY,
    fits:document.documentElement.scrollWidth<=innerWidth && [...document.querySelectorAll("#result,#body")].every(
       n=>!n.clientWidth || n.scrollWidth<=n.clientWidth+1)
  }));
  report.views.push({name,text:content,...metrics});
  if(first)await page.screenshot({path:name+"-first.png"});
  await page.screenshot({path:name+".png",fullPage:true});
  console.log(name);
  check(name+" no overflow",metrics.fits);
  return content;
}
async function design(name){
  await series().waitFor();
  const t=await snap(name,true);
  check(name+" purpose",t.includes("在两分钟内独自找到借书入口"));
  check(name+" primary answer before invitation",t.indexOf("再把图标")>=0 &&
    t.indexOf("再把图标")<t.indexOf("可以先在副本") && t.indexOf("可以先在副本")<t.indexOf("先不要"));
  for(const [i,score] of ["3/10","9/10","7/10","4/10"].entries()){
    check(name+" observation "+score,(await trial("ABCD"[i]).innerText()).includes(score));
  }
  check(name+" middle and latest",await series().locator(".run-benchmark").innerText().then(s=>s.includes("B")) &&
    await series().locator(".run-recent").innerText().then(s=>s.includes("D")));
  const box=await series().boundingBox();
  report.views.at(-1).comparison=box;
  check(name+" comparison visible",box && box.y>=0 && box.y+box.height<=page.viewportSize().height);
  check(name+" no premature handoff",await page.getByLabel("交接材料").count()===0);
}
async function exercise(){
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  report.browser=browser.version();
  await open();
  await design("01-desktop");
  await trial("B").focus();
  await page.keyboard.press("Enter");
  await dialog().waitFor();
  const basis=await snap("02-middle");
  check("version and reason in source",basis.includes("九人独立找到入口") && basis.includes("让人知道这里可以点"));
  await page.keyboard.press("Escape");
  check("focus returns after evidence",await trial("B").evaluate(el=>el===document.activeElement));
  await page.locator(".run-series summary").click();
  check("conditions available",(await snap("03-conditions")).includes("120 秒"));
  await page.locator(".run-series summary").click();
  await page.locator(".run-artifacts button").first().click();
  await button("查看快照文字").click();
  await page.locator(".work-snapshot").waitFor();
  const work=await snap("04-work");
  check("actual held artifact as text",work.includes("B 版借书入口.html") && work.includes("<button>▣ 借书</button>") &&
    await button("▣ 借书").count()===0);
  await button("关闭").click();
  await button("好，准备材料").click();
  const packet=page.getByLabel("交接材料");
  await packet.waitFor();
  const content=await packet.inputValue();
  check("handoff includes benchmark, latest and purpose",content.includes("9/10") && content.includes("4/10") &&
    content.includes("借书入口"));
  check("no repeat accept",!await button("好，准备材料").count());
  await button("全选材料").click();
  check("can copy without sending",await packet.evaluate(el=>el.selectionStart===0 && el.selectionEnd===el.value.length));
  await page.locator(".run-next summary").click();
  await snap("05-handoff");
  await page.locator(".run-next details button").first().click();
  await dialog().waitFor();
  check("handoff evidence opens",Boolean((await snap("06-handoff-source")).trim()));
  await page.keyboard.press("Escape");
  await open("r",narrow);
  await design("07-mobile");
  await button("先不要").click();
  await page.getByText(/已跳过/).waitFor();
  await snap("08-declined");
  check("decline has no delivery",!await page.getByLabel("交接材料").count() && !await button("好，准备材料").count());
  await button("切换会话").click();
  await page.locator(".run-list").waitFor();
  const menu=await snap("09-choose");
  check("reader can choose by title",menu.includes("借书页") && menu.includes("面试前"));
  await page.locator(".run-list button").filter({hasText:"面试前"}).click();
  await page.locator(".run-plan").waitFor();
  const plan=await snap("10-plan",true);
  check("recent answer unchanged",plan.includes("更长的有效期可以减少回源"));
  check("long transcript",plan.includes("74 条发言"));
  check("no unrelated work or saved artifact claim",!plan.includes("借书入口") && !plan.includes("有快照"));
  check("no exercise before acceptance",!plan.includes("这次练习"));
  const topic=title=>page.locator(".run-topic").filter({hasText:title});
  check("person attempted architecture",(await topic("架构").innerText()).includes("本人尝试"));
  check("heard example",(await topic("评估").innerText()).includes("示范") &&
    (await topic("评估").innerText()).includes("未见本人尝试"));
  check("third area not yet observed",(await topic("故障处理").innerText()).includes("未见"));
  await topic("评估").locator("summary").press("Enter");
  check("actual assistant answer",(await snap("11-demonstration")).includes("P95 延迟"));
  await button("核对助手示范原话").click();
  await dialog().waitFor();
  const demo=await snap("12-demonstration-origin");
  check("assistant evidence attributed and read only",demo.includes("助手") && demo.includes("P95 延迟") &&
    await button("更正",dialog()).count()===0);
  await page.keyboard.press("Escape");
  await button("好，开始练习").click();
  await page.getByRole("heading",{name:"这次练习"}).waitFor();
  check("concrete practice after acceptance",(await snap("13-exercise")).includes("评估") &&
    (await page.locator(".run-next p").innerText()).length>20);
  await page.setViewportSize(wide);
  await button("切换会话").click();
  await page.locator(".run-list button").filter({hasText:"借书页"}).click();
  await trial("D").click();
  const replacement="D 版相同条件实测，10/10 人找到了。";
  page.once("dialog",d=>d.accept(replacement));
  await button("更正",dialog()).click();
  await page.locator("#status").getByText("已更正",{exact:false}).waitFor();
  await series().waitFor();
  const corrected=await snap("14-edit");
  check("current edition drives comparison",corrected.includes("10/10") && !corrected.includes("4/10") &&
    !corrected.includes("好，准备材料"));
  await trial("D").click();
  await dialog().waitFor();
  const editions=await snap("15-editions");
  check("old and new are traceable",editions.includes("本人更正") && editions.includes("10/10") && editions.includes("4/10"));
  await button("撤销上次变更").click();
  await page.locator("#status").getByText("已撤销上次变更",{exact:false}).waitFor();
  await series().waitFor();
  check("undo restores old reading",(await snap("16-restored")).includes("4/10") && !(await text()).includes("10/10"));
  const asOf=page.locator("#asof");
  await asOf.fill("2020-01-01");
  await asOf.blur();
  await page.locator("#result>*").first().waitFor();
  const past=await snap("17-history");
  check("no consent in historical view",!past.includes("会话进展") && !past.includes("好，准备材料"));
  await open("t");
  check("off keeps normal reader",!await button("会话进展").count() && (await snap("18-off")).includes("工作全貌"));
  await open("t");
  await design("19-reopened");
  check("no page errors",report.errors.length===0);
  report.complete=true;
}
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
