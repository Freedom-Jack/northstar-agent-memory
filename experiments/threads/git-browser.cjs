const {spawn}=require("node:child_process"),{once}=require("node:events");
const {createInterface}=require("node:readline"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require(process.env.PLAYWRIGHT_CORE),assert=require("node:assert/strict");
const out=path.resolve(process.argv[2]);
fs.mkdirSync(out);
const app=spawn(path.resolve(".venv/Scripts/python.exe"),["-B","-I","-X","utf8",path.join(__dirname,"git-browser.py")],
 {windowsHide:true,cwd:out,stdio:["pipe","pipe","inherit"]});
process.chdir(out);
const closed=once(app,"exit");
const lines=createInterface({input:app.stdout});
let browser;
const data={};
async function main(){
  const {value:url}=await lines[Symbol.asyncIterator]().next();
  assert.ok(/^http:\/\/127\.0\.0\.1:\d+\/#/.test(url));
  browser=await chromium.launch({headless:true,args:["--disable-background-networking"]});
  const page=await browser.newPage({viewport:{width:1280,height:800}});
  page.setDefaultTimeout(90000);
  await page.route("**/*",r=>new URL(r.request().url()).origin===new URL(url).origin?r.continue():r.abort());
  await page.goto(url);
  data.home=await page.locator(".work-line").innerText();
  assert.ok(!/[a-f0-9]{40}|\.txt/.test(data.home) && data.home.includes("Mark successful trial as an example"));
  await page.screenshot({path:path.join(out,"home.png"),fullPage:true});
  await page.locator(".work-open").click();
  await page.locator(".work-evidence").nth(3).waitFor();
  data.work=await page.locator("main").innerText();
  assert.ok(["Add violet captions","Mark successful trial as an example","植物图注初稿"].every(t=>data.work.includes(t)));
  assert.ok(!/[a-f0-9]{40}|\.txt/.test(data.work));
  await page.screenshot({path:path.join(out,"work.png"),fullPage:true});
  data.original=[];
  data.preview=[];
  const dialog=page.getByRole("dialog");
  for(const [label,ref,version] of [
    ["Add violet captions","708ab0e684496c3c948dacd8ec97f33aaf919a41"],
    ["Mark successful trial as an example","6d16bca9a1239a9bd97f6abfd12d935e9c370d5c"],
    ["植物图注初稿","field-caption.txt","第一版"],
    ["工作文件 · field-caption","field-caption.txt","第二版"]
  ]){
    const item=page.locator(".work-timeline .work-evidence",{hasText:label});
    await item.getByRole("button",{name:"查看产物"}).click();
    await dialog.waitFor();
    data.original.push((await dialog.innerText()).includes(ref));
    if(version){
      await dialog.getByRole("button",{name:"查看快照文字"}).click();
      const content=await dialog.locator(".work-snapshot").innerText();
      data.preview.push(content);
      assert.ok(content.includes(version));
    }
    await page.keyboard.press("Escape");
    await dialog.waitFor({state:"hidden"});
  }
  assert.ok(data.original.every(Boolean)&&data.preview.length===2);
  data.ok=true;
}
main().catch(e=>{process.exitCode=1;console.error(e.message.replace(/\/#[\w-]+/g,"/#..."))}).finally(async()=>{
 if(browser)await browser.close();
 app.stdin.end("q\n");data.exit=(await closed)[0];if(data.exit!==0)process.exitCode=1;
 fs.writeFileSync(path.join(out,"check.json"),JSON.stringify(data,null,2));
 console.log(data);
});
