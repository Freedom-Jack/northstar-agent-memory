"use strict";
const el=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("northstar-reader");
if(location.hash.length>1)sessionStorage.setItem("northstar-reader",token);
history.replaceState(null,"",location.pathname);
let map={topics:[]},active="",dateRevision=0;
function add(parent,tag,text,cls){
  const item=document.createElement(tag);item.textContent=text;
  if(cls)item.className=cls;parent.append(item);return item;
}
function button(parent,label,fn){
  const b=add(parent,"button",label);b.type="button";b.onclick=()=>Promise.resolve(fn()).catch(fail);return b;
}
function fail(error){if(error.name!=="AbortError")el("status").textContent=error.message;}
async function api(name,args={}){
  const revision=dateRevision,asOf=el("asof").value;
  if(asOf && name!=="keepalive")args={...args,as_of:asOf};
  const response=await fetch("/api",{method:"POST",headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({name,args})});
  const data=await response.json();
  if(revision!==dateRevision || asOf!==el("asof").value)throw new DOMException("日期已变更","AbortError");
  if(response.status===403)throw Error("连接已失效，请从 Northstar 重新打开地图。");
  if(!response.ok)throw Error(data.error||"读取失败");
  if(data.status==="read_off")throw Error("此项目或会话已关闭记忆读取。");
  if(data.status==="selection_changed")throw Error("读者的来源权限已更改。请按当前权限重试。");
  return data;
}
setInterval(()=>{if(!document.hidden)api("keepalive").catch(()=>{});},60000);
const kinds={goal:"目标",constraint:"约束",decision:"决定",question:"未决问题",result:"结果",conclusion:"结论",view:"观点",principle:"原则",plan:"计划",hypothesis:"假设",work:"工作记录",quote:"引文",assistant:"助手建议"};
const authors={user_stated:"本人原话",user_corrected:"本人更正",adopted_assistant:"本人已采纳的助手建议",not_adopted:"未采纳的助手建议",system_inference:"系统推断",quoted_material:"引述材料",archived_paste:"粘贴的原始材料",archived_user_turn:"本人发言原文",work_event:"工作产物"};
async function saveSnapshot(sourceId,work){
  const saved=work.snapshot;
  const filename=(work.ref.split(/[\\/]/).pop()||"snapshot").replace(/[^\p{L}\p{N} ._-]/gu,"_").slice(0,100)||"snapshot";
  const handle=saved.size>8*1024*1024&&window.showSaveFilePicker?await window.showSaveFilePicker({suggestedName:filename}):null;
  const stream=handle?await handle.createWritable():null;
  const chunks=[];let offset=0;
  try{
    do{
      const result=await api("source",{source_id:sourceId,message_id:work.id,snapshot_offset:offset});
      const snapshot=result.work[0]?.snapshot,chunk=snapshot?.chunk;
      if(snapshot?.sha256!==saved.sha256||chunk?.offset!==offset)throw Error("快照已变化，请重新打开。");
      const bytes=Uint8Array.from(atob(chunk.data),c=>c.charCodeAt(0));
      if(stream)await stream.write(bytes);else chunks.push(bytes);
      offset=chunk.next;
    }while(offset!==null);
    if(stream){await stream.close();return;}
    const url=URL.createObjectURL(new Blob(chunks,{type:"application/octet-stream"}));
    const a=document.createElement("a");a.href=url;a.download=filename;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
  }catch(e){if(stream)await stream.abort();throw e;}
}
async function detail(row){
  const data=await api("source",{source_id:row.source_id,message_id:row.message_id});
  const body=el("body");body.replaceChildren();
  add(body,"h2","来源与变更");add(body,"p",[row.topic,data.app, row.occurred_at].filter(Boolean).join(" · "),"meta");
  for(const m of data.messages){add(body,"h3",m.speaker+" · "+m.origin);add(body,"p",m.text);}
  for(const w of data.work||[]){
    add(body,"h3",w.label||w.kind);add(body,"p",w.ref);
    if(w.git){add(body,"p",w.git.project_folder,"meta");add(body,"code",w.git.command_in_project);}
    if(w.snapshot)button(body,"保存工作快照（"+w.snapshot.size+" 字节）",()=>saveSnapshot(data.source_id,w));
  }
  if(data.locator?.kind==="url"){const link=add(body,"a","在原聊天中打开");link.href=data.locator.value;link.target="_blank";link.rel="noopener noreferrer";}
  if(data.locator?.kind==="command")add(body,"p",data.locator.value,"meta");
  add(body,"p",row.reason||row.attribution,"meta");
  if(row.change_evidence)button(body,"查看导致变更的原文",async()=>{
    const basis=await api("source",row.change_evidence);
    for(const msg of basis.messages){add(body,"h3","变更依据 · "+msg.speaker);add(body,"p",msg.text);}
  });
  if(el("asof").value || row.kind==="source_passage"){el("detail").showModal();return;}
  button(body,"更正",async()=>{const text=prompt("更正后的内容",row.text);if(!text)return;await edit(row,"replace",text);});
  button(body,"撤回",async()=>{if(confirm("从当前知识中撤回这条记录？"))await edit(row,"retract");});
  if(row.version>1)button(body,"撤销上次变更",()=>edit(row,"undo"));
  button(body,"调整主题",async()=>{const text=prompt("主题，可用 / 表示子主题",row.topic);if(text)await edit(row,"retopic",text);});
  el("detail").showModal();
}
async function edit(row,action,text=""){
  await api("correct",{item_id:row.id,action,text,expected_version:row.version});
  el("detail").close();await refresh();
}
function entry(parent,row){
  const div=add(parent,"section","","entry");
  add(div,"small",[kinds[row.kind]||"原文",(row.occurred_at||"").slice(0,10),authors[row.attribution]||row.attribution,"版本 "+row.version].join(" · "));
  add(div,"p",row.display||row.text);button(div,"查看依据",()=>detail(row));
}
function activeRows(){return map.topics.flatMap(t=>[...t.ideas,...t.questions,...t.contextual,...t.passages]);}
function show(topic){
  active=topic;el("status").textContent="";const parent=el("result");parent.replaceChildren();
  const data=map.topics.find(t=>t.topic===topic);
  el("title").textContent=topic||"知识地图";
  if(!data){add(parent,"p","本项目暂时没有已整理的内容。可以在已连接的聊天中继续工作，或导入已选会话。");return;}
  for(const [key,label] of [["ideas","当前理解"],["questions","未解决的问题"],["contextual","分歧与适用条件"],["changes","变化与撤回"],["passages","系统归类的原文摘录"]]){
    const items=data[key];if(!items.length)continue;
    add(parent,"h2",label);
    const ordered=[...items].reverse();for(const row of ordered.slice(0,5))entry(parent,row);
    if(ordered.length>5){
      const more=add(parent,"details");add(more,"summary","其余 "+(ordered.length-5)+" 条");
      for(const row of ordered.slice(5))entry(more,row);
    }
  }
  const rows=activeRows();
  const links=(map.relations||[]).map(r=>[r,rows.find(x=>x.id===r.left_id),rows.find(x=>x.id===r.right_id)])
    .filter(([,a,b])=>a&&b&&(a.topic===topic||b.topic===topic));
  if(links.length)add(parent,"h2","已确认联系");
  for(const [r,a,b] of links){const block=add(parent,"div","","section");button(block,a.text,()=>detail(a));add(block,"small",r.reason);button(block,b.text,()=>detail(b));}
}
async function refresh(){
  el("candidates").hidden=Boolean(el("asof").value);
  el("result").replaceChildren();el("topics").replaceChildren();map=await api("overview");
  function branches(parent,tree,path=""){
    for(const [name,children] of Object.entries(tree)){
      const full=path?path+" / "+name:name;
      const t=map.topics.find(row=>row.topic.split("/").map(s=>s.trim()).join(" / ")===full);
      if(t)button(parent,name,()=>show(t.topic));else add(parent,"h3",name);
      if(Object.keys(children).length)branches(add(parent,"div","","section"),children,full);
    }
  }
  branches(el("topics"),map.tree);
  show(map.topics.some(t=>t.topic===active)?active:(map.topics[0]?.topic||""));
}
el("search").onsubmit=async event=>{
  event.preventDefault();try{const data=await api("recall",{query:el("query").value,mode:"pull"});const result=el("result");result.replaceChildren();el("title").textContent="查找结果";el("status").textContent=data.items.length+" 条";for(const row of data.items)entry(result,row);}catch(e){fail(e);}
};
el("candidates").onclick=async()=>{
  if(el("asof").value)return;
  try{const data=await api("candidates");const body=el("result");body.replaceChildren();el("title").textContent="候选联系";
    if(!data.relations.length)add(body,"p","当前没有候选联系。");
    const rows=activeRows();
    for(const r of data.relations){const section=add(body,"section","","entry");
      for(const id of [r.left_id,r.right_id]){const row=rows.find(x=>x.id===id);if(row)button(section,row.text,()=>detail(row));}
      add(section,"p",r.reason);
      for(const [label,value] of [["确认联系",true],["忽略",false]])button(section,label,async()=>{await api("decide",{relation_id:r.id,confirm:value});await refresh();});
    }
  }catch(e){fail(e);}
};
el("close").onclick=()=>el("detail").close();
el("refresh").onclick=()=>refresh().catch(fail);
el("asof").onchange=()=>{
  dateRevision++;map={topics:[]};
  if(el("detail").open)el("detail").close();
  el("body").replaceChildren();el("status").textContent="";el("title").textContent="知识地图";
  refresh().catch(fail);
};
refresh().catch(fail);
