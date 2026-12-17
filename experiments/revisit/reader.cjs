// Offline browser check. The demo never imports this file or receives the assertions.
// node experiments/revisit/reader.cjs NEW_OUTPUT_DIRECTORY [PYTHON]
// Set PLAYWRIGHT_CORE to an existing local package directory if it is outside node_modules.
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const {createHash}=require("node:crypto");
const {createInterface}=require("node:readline");
const {chromium}=require(process.env.PLAYWRIGHT_CORE || "playwright-core");

if(!process.argv[2])throw Error("Supply a new output directory");
const target=path.resolve(process.argv[2]);
const python=process.argv[3]?path.resolve(process.argv[3]):path.resolve(__dirname,"../../.venv",
  process.platform==="win32"?"Scripts/python.exe":"bin/python");
fs.mkdirSync(target);
process.chdir(target);
const record={views:[],errors:[],checks:[],handoffs:[]};
const app=spawn(python,["-B","-I","-X","utf8",path.resolve(__dirname,"demo.py"),"--no-browser"],
  {windowsHide:true,stdio:["pipe","pipe","inherit"]});
const stopped=once(app,"exit");
const output=createInterface({input:app.stdout})[Symbol.asyncIterator]();
let browser,page;
const correction="修伞摊现在用刻号铜牌。";
const button=(scope,name)=>scope.getByRole("button",{name,exact:true});
const card=words=>page.locator(".entry").filter({has:page.locator(".statement").filter({hasText:words})});
const dialog=()=>page.getByRole("dialog");
const check=(label,ok)=>{
  record.checks.push({label,ok:Boolean(ok)});
  assert.ok(ok,label);
};

async function open(){
  let url;
  for(;;){
    const {value,done}=await output.next();
    if(done)throw Error("Reader exited before it became available");
    if(/^http:\/\/127\.0\.0\.1:\d+\/#[\w-]+$/.test(value)){url=value;break;}
  }
  if(page)await page.close();
  page=await browser.newPage({viewport:{width:1280,height:860},locale:"zh-CN"});
  page.setDefaultTimeout(15000);
  await page.route("**/*",route=>new URL(route.request().url()).origin===new URL(url).origin
    ?route.continue():route.abort());
  page.on("pageerror",error=>record.errors.push(error.name));
  await page.goto(url);
  await page.locator("#result").getByRole("heading").first().waitFor();
}

async function capture(name){
  const text=await (await dialog().isVisible()?dialog():page.getByRole("main")).innerText();
  record.views.push({name,text});
  await page.screenshot({path:path.join(target,name+".png"),fullPage:true});
  check(name+" fits",await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  return text;
}

async function showSource(row,link,words,name,readOnly=true){
  await button(row,link).click();
  await dialog().waitFor();
  const contents=await capture(name);
  check(name+" original",contents.includes(words) && contents.includes("本人 · 原话"));
  if(readOnly){
    check(name+" read only",await button(dialog(),"更正").count()===0);
    await button(dialog(),"关闭").click();
  }
}

async function search(words){
  await page.getByRole("textbox",{name:"检索当前项目"}).fill(words);
  await button(page,"查找").click();
}

// Use only the demo's read-only h command. Keep the temporary URL and process
// output out of the record. Stable hashes let us compare references across reads.
const digest=s=>s?createHash("sha256").update(s).digest("hex"):null;
const ref=r=>({id:digest(r.id),source_id:digest(r.source_id),message_id:digest(r.message_id),version:r.version});
async function handoff(stage){
  app.stdin.write("h\n");
  for(;;){
    const {value,done}=await output.next();
    if(done)throw Error("Demo ended before handoff");
    if(!value.startsWith("HANDOFF "))continue;
    let data;
    try{data=JSON.parse(value.slice("HANDOFF ".length));}
    catch{throw Error("Malformed handoff");}
    const decision=data.state?.decision||[];
    const pending=data.state?.needs_confirmation||[];
    const snapshot=row=>({
      ...ref(row),kind:row.kind,text:row.text,status:row.status,validity:row.validity,
      use:row.use,attribution:row.attribution,action:row.action,
      context_evidence:row.context_evidence?{...ref(row.context_evidence),
        speaker:row.context_evidence.speaker,text:row.context_evidence.text}:null,
      predecessor_evidence:(row.predecessor_evidence||[]).map(ref)
    });
    record.handoffs.push({stage,scope:digest(data.scope),decision:decision.map(snapshot),
      needs_confirmation:pending.map(snapshot)});
    return data;
  }
}

function verifyHandoffs(afterEdit,afterUndo){
  const snapshots=[afterEdit,afterUndo];
  const choices=[];
  for(const [i,data] of snapshots.entries()){
    const stage=record.handoffs[i].stage;
    const decisions=data.state?.decision||[];
    const rows=decisions.filter(row=>row.text.includes("修伞摊"));
    check(stage+" one current choice",rows.length===1 && rows[0].status==="active" &&
      rows[0].validity==="current" && rows[0].use==="evidence_only");
    const [row]=rows;
    choices.push(row);
    const prior=row.predecessor_evidence||[];
    check(stage+" predecessor reference only",prior.length===1 && prior[0].id && prior[0].id!==row.id &&
      prior[0].version>0 && prior[0].source_id && prior[0].message_id && !prior[0].text &&
      !JSON.stringify(data).includes("丢了也好补"));
    check(stage+" weekend change and weekday retained",decisions.some(r=>r.text.includes("直接进") &&
      r.context_evidence?.text.includes("空着两把椅子")) && decisions.some(r=>r.text.includes("志愿者常带新人来")) &&
      !decisions.some(r=>r.text.includes("临时缺席")));
    check(stage+" unresolved scope stays pending",!decisions.some(r=>r.text.includes("钢琴")) &&
      data.state.needs_confirmation?.some(r=>r.text.includes("钢琴") && r.validity==="pending"));
  }
  const [edited,restored]=choices;
  check("edited text without the original observation",edited.text===correction && edited.attribution==="user_corrected" &&
    !edited.context_evidence && !JSON.stringify(afterEdit).includes("铝牌"));
  check("undo restored the original observation",restored.text.includes("刻号铝牌") && restored.attribution==="user_stated" &&
    restored.context_evidence?.text.includes("号码都洇掉了") && restored.context_evidence.speaker==="user" &&
    restored.context_evidence.message_id===restored.message_id && !JSON.stringify(afterUndo).includes("铜牌"));
  check("same project and item, newer version",afterEdit.scope && afterEdit.scope===afterUndo.scope &&
    edited.id===restored.id && restored.version>edited.version && edited.message_id===restored.message_id &&
    edited.source_id===restored.source_id);
  const prior=edited.predecessor_evidence[0];
  check("same historical endpoint",["id","version","source_id","message_id"].every(key=>
    restored.predecessor_evidence[0][key]===prior[key]));
}

async function inspect(){
  browser=await chromium.launch({headless:true,args:["--disable-background-networking","--disable-component-update"]});
  record.browser=browser.version();
  await open();
  const home=await capture("01-home");
  await page.setViewportSize({width:360,height:760});
  await capture("02-narrow");
  check("three topics",home.includes("决定与变化") && home.includes("天文台开放夜") && home.includes("合唱团巡演"));
  const current=await page.locator(".decision:not(.unresolved)>.statement").allInnerTexts();
  check("changed choice",current.some(t=>t.includes("铝牌")) && !current.some(t=>t.includes("丢了也好补")));
  check("weekday preserved",current.some(t=>t.includes("志愿者常带新人来")));
  check("weekend changed",current.some(t=>t.includes("直接进")) && !current.some(t=>t.includes("临时缺席")));
  check("unresolved scope",!current.some(t=>t.includes("钢琴")) &&
    (await page.locator(".unresolved").allInnerTexts()).some(t=>t.includes("钢琴")));
  await showSource(card("铝牌"),"查看之前的原话","便宜，丢了也好补","03-original");
  await page.setViewportSize({width:1280,height:860});
  await showSource(card("直接进"),"查看当时的原话","空着两把椅子","04-observation");
  await showSource(card("直接进"),"查看之前的原话","临时缺席","05-weekend");
  await search("修伞摊现在怎么给伞做标记？我为什么换了办法？");
  await page.getByRole("heading",{name:"查找结果",exact:true}).waitFor();
  await capture("06-search");
  check("current result first",(await page.locator(".entry>.statement").first().innerText()).includes("铝牌"));
  await button(page,"对照经历").click();
  await page.getByRole("heading",{name:"核对决定变化",exact:true}).waitFor();
  const compare=await capture("06-compare");
  check("decision history only",compare.includes("没有生成新推断或建议") && !compare.includes("如果用到这次"));
  await showSource(card("铝牌"),"查看之前的原话","丢了也好补","06-compare-original");
  await search("这次从零重新想，别沿用旧安排。");
  await page.getByText("本次未读取记忆。",{exact:true}).waitFor();
  const off=await capture("07-off");
  check("no recalled content",!["铝牌","纸签","合唱团","天文台"].some(t=>off.includes(t)));
  await button(page,"刷新").click();
  await showSource(card("铝牌"),"查看依据","号码都洇掉了","08-replacement",false);
  page.once("dialog",d=>d.accept(correction));
  await button(dialog(),"更正").click();
  await card(correction).waitFor();
  await capture("09-corrected");
  app.stdin.write("r\n");
  await open();
  await capture("10-reopened");
  check("correction persisted",(await card(correction).count())===1 &&
    (await card("铝牌").count())===0);
  const afterEdit=await handoff("reopened");
  await showSource(card(correction),"查看之前的原话","便宜，丢了也好补","11-before-correction");
  await button(card(correction),"查看依据").click();
  await button(dialog(),"看版本变化").click();
  await dialog().locator(".versions").waitFor();
  const history=await capture("12-versions");
  check("original and correction distinct",history.includes("本人更正") && history.includes(correction) && history.includes("铝牌"));
  await button(dialog(),"撤销上次变更").click();
  await card("铝牌").waitFor();
  const undone=await capture("13-undo");
  check("undo restored the observation",undone.includes("号码都洇掉了"));
  check("undo kept the superseded decision historical",await card("丢了也好补").count()===0);
  const afterUndo=await handoff("undo");
  verifyHandoffs(afterEdit,afterUndo);
  await page.getByLabel("查看此日期的历史状态").fill("2099-12-31");
  await page.getByRole("heading",{name:"当时的做法",exact:true}).waitFor();
  await showSource(card("铝牌"),"查看依据","号码都洇掉了","14-readonly");
  await page.getByLabel("查看此日期的历史状态").fill("");
  await page.getByRole("heading",{name:"现在的做法",exact:true}).waitFor();
  await button(page.getByRole("navigation"),"天文台开放夜").click();
  await page.getByRole("heading",{name:"天文台开放夜",exact:true}).waitFor();
  const topic=await capture("15-topic");
  check("topic includes change",topic.includes("当前理解") && topic.includes("直接进"));
  check("no page errors",record.errors.length===0);
  record.complete=true;
}

inspect().catch(async error=>{
  if(page && !page.isClosed())await capture("failure").catch(()=>{});
  record.failure=error.message.replace(/\/#[\w-]+/g,"/#...");
  console.error(record.failure);
  process.exitCode=1;
}).finally(async()=>{
  try{
    if(browser)await browser.close();
  }finally{
    if(app.exitCode===null)app.stdin.end("q\n");
    record.exitCode=(await stopped)[0];
    if(record.exitCode!==0)process.exitCode=1;
    fs.writeFileSync(path.join(target,"reader.json"),JSON.stringify(record,null,2)+"\n",{flag:"wx"});
    console.log(record.checks.length,"checks,",record.views.length,"screens,",record.complete?"complete":"incomplete");
  }
});
