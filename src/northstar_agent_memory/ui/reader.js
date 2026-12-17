"use strict";
const el=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("northstar-reader");
if(location.hash.length>1)sessionStorage.setItem("northstar-reader",token);
history.replaceState(null,"",location.pathname);
let map={topics:[]},active,dateRevision=0;
const access=readerAccess();
el("skip").onclick=event=>{event.preventDefault();el(progressReader.active?"title":"query").focus();};
function add(parent,tag,text,cls){
  const item=document.createElement(tag);item.textContent=text;
  if(cls)item.className=cls;parent.append(item);return item;
}
function button(parent,label,fn){
  const b=add(parent,"button",label);b.type="button";b.onclick=()=>Promise.resolve(fn()).catch(fail);return b;
}
function fail(error){
  if(error.name==="AbortError")return;
  dateRevision++;
  progressReader.reset();
  workReader.reset();
  if(el("detail").open)el("detail").close();
  el("body").replaceChildren();
  el("result").replaceChildren();
  // A permission change can remove an entire topic. Do not keep stale
  // endpoints available to a later search, even via the cached map.
  map={topics:[]};active=undefined;
  el("title").textContent="知识地图";
  el("topics").replaceChildren();
  for(const id of ["decisions","candidates","compare","recollect"])el(id).hidden=true;
  el("status").textContent=error.message;
}
async function request(name,args,signal){
  const response=await fetch("/api",{method:"POST",signal,cache:"no-store",headers:{
    "Authorization":"Bearer "+token,"Content-Type":"application/json"
  },body:JSON.stringify({name,args})});
  return {response,data:await response.json()};
}
async function api(name,args={}){
  const revision=dateRevision,asOf=el("asof").value,permission=access.revision();
  if(!permission)throw new DOMException("读取已暂停","AbortError");
  if(asOf)args={...args,as_of:asOf};
  const {response,data}=await request(name,args);
  if(revision!==dateRevision || asOf!==el("asof").value){
    if(name==="direction")progressReader.cancel(data.suggestion);
    throw new DOMException("日期已变更","AbortError");
  }
  if(response.status===403 || (response.ok && response.headers.get("X-Read-Revision")!==permission)){
    if(name==="direction")progressReader.cancel(data.suggestion);
    access.recheck();
    throw new DOMException("重新核对权限","AbortError");
  }
  if(!response.ok)throw Error(data.error||"读取失败");
  if(data.status==="read_off")throw Error("本次未读取记忆。");
  if(data.status==="maintenance_pending")throw Error("有些记录尚未核对，暂不展示当前决定。请在整理完成后刷新。若已暂停更新，可先恢复更新。");
  if(data.status==="selection_changed")throw Error("读者的来源权限已更改。请按当前权限重试。");
  return data;
}
const kinds={goal:"目标",constraint:"约束",decision:"决定",question:"未决问题",result:"结果",conclusion:"结论",view:"观点",principle:"原则",plan:"计划",hypothesis:"假设",work:"工作记录",quote:"引文",assistant:"助手建议"};
Object.assign(kinds,{decision_change:"决定变更",needs_confirmation:"所指不明 · 待确认"});
const authors={user_stated:"本人原话",user_corrected:"本人更正",adopted_assistant:"本人已采纳的助手建议",not_adopted:"未采纳的助手建议",system_inference:"系统推断",quoted_material:"引述材料",archived_paste:"粘贴的原始材料",archived_user_turn:"本人发言原文",work_event:"工作产物"};
const statuses={disputed:"所指待确认，暂不使用",superseded:"已被后续记录替代",retracted:"已撤回",paused:"已暂停",retired:"已经结束",cancelled:"已取消",uncertain:"意图待确认",declined:"已拒绝"};
const actions={extract:"整理",replace:"本人更正",adopt:"采纳",undo:"撤销更改",retract:"本人撤回",retopic:"调整主题",
  natural_withdraw:"后续撤回",supersede:"后续替换",reinstate:"重新采用",dispute:"待核对"};
function readableTime(stamp){
  if(!stamp || !Number.isFinite(Date.parse(stamp)))return stamp;
  return new Date(stamp).toISOString().slice(0,19).replace("T"," ")+" UTC";
}
function speakerOf(message){
  const who={user:"本人",assistant:"助手",tool:"工具",system:"系统"};
  const origin={typed:"原话",pasted:"粘贴的原文",assistant_output:"原始回复"};
  return [who[message.speaker]||message.speaker,origin[message.origin]||message.origin].filter(Boolean).join(" · ");
}
function previewSnapshot(parent,sourceId,work){
  const saved=work.snapshot;
  if(!saved || saved.size>48*1024 || !/^text\//i.test(saved.media_type||""))return;
  const open=button(parent,"查看快照文字",async()=>{
    open.disabled=true;
    const current=await api("source",{source_id:sourceId,message_id:work.id,snapshot_offset:0});
    if(!open.isConnected || !el("detail").open)return;
    const snapshot=current.work.find(w=>w.id===work.id)?.snapshot,chunk=snapshot?.chunk;
    if(snapshot?.sha256!==saved.sha256 || chunk?.offset!==0 || chunk.next!==null)
      throw Error("快照已变化，请重新打开。");
    const raw=Uint8Array.from(atob(chunk.data),c=>c.charCodeAt(0));
    if(raw.length!==saved.size)throw Error("快照不完整，请重新打开。");
    let text;
    try{text=new TextDecoder("utf-8",{fatal:true}).decode(raw);}
    catch{open.textContent="无法预览这种编码，请保存快照";return;}
    const block=add(parent,"pre",text,"work-snapshot");
    open.replaceWith(block);block.tabIndex=-1;block.focus();
  });
}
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
function attribution(row){
  if(row.attribution==="assistant_context")return "助手相邻原话 · 仅供核对，采纳情况未知";
  if(row.adoption_status==="partial")return "助手完整回答 · 本人仅确认了其中一部分";
  if(row.stance==="unconfirmed"){
    const who=row.attribution==="user_corrected"?"本人更正":"用户发言原文";
    return who+(row.evidence_type==="proposal"?" · 提议，未确认采纳":" · 立场未确认");
  }
  return authors[row.attribution]||row.attribution;
}
function reference(parent,label,ref,source){
  if(!ref?.message_id || ref.source_id!==source)return;
  const item=add(parent,"div","","evidence");
  const open=button(item,label,async()=>{
    open.disabled=true;
    const {text,attribution}=await api("direction_evidence",{source_id:source,ref});
    if(!text)throw Error("依据已更改或不可用，请重新检查这段会话。");
    const speaker=ref.speaker==="user"?"用户":"助手";
    const author=attribution==="user_corrected"?"本人更正 · 原发言来自"+speaker:speaker;
    add(item,"small",[author,(ref.occurred_at||"").slice(0,10),"版本 "+ref.version].join(" · "));
    add(item,"p",text);
  });
}
function review(view,source_id,{state,suggestion,practice_available}){
  add(view,"h2","本次会话");
  const labels={paused:"已暂停",deep_dive:"正在深入",exploring:"正在探索",declined:"已拒绝",
    cancelled:"目标已取消",uncertain:"当前意图待确认",unavailable:"无法完整核对这段对话",
    unconfirmed:"当前目标待确认",no_goal:"这段对话还没有能确认的目标。"};
  if(labels[state.status])add(view,"p",labels[state.status]);
  if(state.goal){
    add(view,"small","目标依据 · 用户原话");
    add(view,"p",state.goal.text);
    for(const note of state.goal.clarifications||[])add(view,"p",note.text);
    if(state.diagnostics)reference(view,"核对目标原话",state.goal,source_id);
  }
  const d=state.diagnostics;
  if(d?.input_rows>0){
    add(view,"small","已检查 "+d.input_rows+" 条发言，选取 "+d.kept_rows+" 条核对进度。仅在你主动查看时给建议。");
    if(d.omitted_feedback)add(view,"small","有 "+d.omitted_feedback+" 条长反馈未完整纳入，未据此判断能力。");
  }
  if(state.priority?.length)add(view,"p","优先顺序 · "+state.priority.join(" → "));
  if(state.excluded?.length)add(view,"p","暂不安排 · "+state.excluded.join("、"));
  const controls=[...(state.history||[]),...(state.constraints||[])];
  if(controls.length){
    const changes=add(view,"details");
    add(changes,"summary","目标与限制的变化");
    for(const record of controls){
      if(record.status)add(changes,"small",({...labels,superseded:"目标已变更"})[record.status]||"曾经的目标");
      if(record.goal)add(changes,"p",record.goal.text);
      reference(changes,record.goal?"查看原目标":"查看限制",record.goal||record,source_id);
      reference(changes,"查看变更依据",record.ended_by,source_id);
    }
  }
  if(state.clarification)add(view,"p",state.clarification);
  if(state.evidence?.length){
    const refs=add(view,"details");
    add(refs,"summary","回看本人发言");
    for(const [i,ref] of state.evidence.entries())reference(refs,"发言 "+(i+1),ref,source_id);
  }
  if(state.goal && Object.keys(state.coverage).length){
    add(view,"small",state.coverage_basis==="suggested"?"建议检查的范围，可在聊天里改方向。":"按这段对话里提出的范围");
    if(state.current_topic)add(view,"p","当前在谈「"+state.current_topic+"」 · "+state.current_stage);
    const list=add(view,"ul","","progress");
    for(const [topic,record] of Object.entries(state.coverage)){
      const li=add(list,"li",topic+" · "+record.stage);
      if(!record.best)continue;
      if(record.best.basis)add(li,"small"," · "+record.best.basis);
      const refs=add(li,"details");
      add(refs,"summary","查看进度依据");
      reference(refs,"本人发言",record.best.activity,source_id);
      reference(refs,"回看结果",record.best.result,source_id);
      if(record.latest?.activity?.message_id!==record.best.activity?.message_id){
        reference(refs,"最近一次",record.latest?.activity,source_id);
        reference(refs,"最近结果",record.latest?.result,source_id);
      }
    }
    add(view,"small","各项范围可能重叠。未见证据只表示这段对话没有对应记录，不能据此判断能力。");
  }
  view.scrollIntoView({block:"nearest"});
  if(!suggestion && practice_available && !["paused","deep_dive","declined","cancelled","exploring"].includes(state.status)){
    const ask=button(view,"给我一项练习建议",async()=>{
      ask.disabled=true;ask.textContent="正在核对练习方向…";
      const next=await api("direction",{source_id,practice:true});
      if(!ask.isConnected || !el("detail").open)return;
      view.replaceChildren();review(view,source_id,{...next,practice_available:false});
    });
    return;
  }
  if(!suggestion || !state.goal || state.status!=="active")return;
  const step=add(view,"section","","next");
  add(step,"h3","下一步建议");
  add(step,"p",suggestion.reason);
  add(step,"p",suggestion.action);
  async function reply(text){
    if(!step.isConnected || !el("detail").open || el("asof").value)return;
    step.replaceChildren();
    const result=await api("respond",{source_id,offer_id:suggestion.id,reply:text});
    if(!step.isConnected || !el("detail").open)return;
    add(step,"p",result.exercise||result.clarification||(text==="先不要"?"已跳过。":"未启动，请重新查看这项建议。"));
    step.scrollIntoView({block:"nearest"});
  }
  button(step,"好，开始吧",()=>reply("好"));
  button(step,"先不要",()=>reply("先不要"));
  if(state.diagnostics){
    const form=add(step,"form");
    const field=add(form,"input");
    field.setAttribute("aria-label","回复这项建议");
    field.placeholder="或直接回复这项建议";
    field.autocomplete="off";field.required=true;
    add(form,"button","发送回复").type="submit";
    form.onsubmit=event=>{
      event.preventDefault();
      if(field.value.trim())reply(field.value.trim()).catch(fail);
    };
  }
  step.scrollIntoView({block:"nearest"});
}
function indexMap(data){
  // Preserve the exact edition named by a change, including across topics.
  // A shared word, a date or even the same message can refer to other items.
  const editions=new Map(),latest=new Map();
  for(const t of data.topics){
    for(const row of [...t.ideas,...t.contextual,...t.passages,...t.questions,...t.changes]){
      if(!editions.has(row.id))editions.set(row.id,new Map());
      editions.get(row.id).set(row.version,row);
      if(!latest.has(row.id) || row.version>latest.get(row.id).version)latest.set(row.id,row);
    }
  }
  return {...data,editions,latest};
}
function exactEdition(data,ref){
  const row=data.editions?.get(ref.id)?.get(ref.version);
  if(row && row.message_id===ref.message_id && row.source_id===ref.source_id)return row;
}
function isPast(row){
  return map.latest?.get(row.id)?.version>row.version;
}
function decision(row){
  if(row.validity==="unconfirmed" || row.stance==="unconfirmed" ||
     !["user_stated","user_corrected","adopted_assistant"].includes(row.attribution))return false;
  return ["decision","decision_change","needs_confirmation"].includes(row.kind)
    || row.attribution==="adopted_assistant" || Boolean(row.predecessor_evidence?.length);
}
function sameEdition(index,row){
  const listed=exactEdition(index,row);
  return Boolean(listed && ["kind","status","validity","attribution","text"].every(k=>listed[k]===row[k]));
}
function needsLinkedHistory(index,row){
  // A stand-alone hit needs no history. Linked evidence requires a
  // fresh check of every referenced version before using the open map.
  return row.status!=="active" || row.as_of || row.predecessor_evidence?.length ||
    row.exception_evidence?.length || row.context_evidence || row.change_evidence ||
    index.latest?.get(row.id)?.version!==row.version || !sameEdition(index,row);
}
function checkedOnPage(index,decisions,checks){
  if(!Array.isArray(checks) || !checks.length || checks.length>48)return false;
  const refs=decisions.flatMap(row=>[row,...(row.predecessor_evidence||[]),...(row.exception_evidence||[])]);
  return decisions.every(row=>sameEdition(index,row) && (row.status!=="active" ||
      index.latest.get(row.id)?.version===row.version)) &&
    refs.every(ref=>checks.some(c=>c.id===ref.id && c.version===ref.version &&
      c.message_id===ref.message_id && c.source_id===ref.source_id &&
      c.latest===index.latest.get(c.id)?.version && sameEdition(index,c)));
}
function canUndo(row){
  if(row.version<=1 || row.status==="superseded")return false;
  const versions=map.editions?.get(row.id);
  if(!versions)return true;
  let count=0;
  for(const v of [...versions.values()].sort((a,b)=>a.version-b.version)){
    if(v.action==="review")count=1;
    else if(v.action==="undo")count=Math.max(1,count-1);
    else count++;
  }
  return count>1;
}
function sourceRef(ref){
  return {source_id:ref.source_id,message_id:ref.message_id};
}
function identifyEvidence(element,row){
  for(const [key,value] of Object.entries({sourceId:row.source_id,messageId:row.message_id,
    itemId:row.id,version:row.version,attribution:row.attribution,start:row.start,end:row.end})){
    if(value!==undefined && value!==null)element.dataset[key]=String(value);
  }
  return element;
}
async function detail(row,{readOnly=false,label=""}={}){
  const excerpt=row.evidence_type?row:null;
  let data;
  if(row.basis && row.kind!=="source_passage"){
    // Resolve the item again. An open dialog must not offer an edit based on
    // an earlier selection or on the excerpt used by the assistant.
    const fresh=await api("overview");
    const current=activeRows(fresh).find(r=>r.id===row.id && r.version===row.version);
    if(!fresh.compare_enabled || !current)throw Error("记录或选区已变更，请重新查找。");
    row=current;
  }else if(row.id && decision(row)){
    const latest=map.latest?.get(row.id)?.version;
    if(!latest)throw Error("请从当前版本重新打开原话。");
    data=await api("edition_source",{...sourceRef(row),id:row.id,version:row.version,latest});
    const current=data.edition;
    if(!current || current.status!==row.status || current.kind!==row.kind ||
       current.id!==row.id || current.version!==row.version || current.text!==row.text){
      throw Error("记录或可见范围已变更，请刷新后再查。");
    }
    row=current;
  }
  if(!data)data=await api("source",sourceRef(row));
  if(row.message_id && (data.source_id!==row.source_id ||
      ![...data.messages,...(data.work||[])].some(item=>item.id===row.message_id)))
    throw Error("无法核对这条原话，请刷新后再查。");
  const body=el("body");body.replaceChildren();
  add(body,"h2",label||"来源与变更");
  const title=data.title || (row.topic==="Conversation"?"对话":row.topic);
  const app={"northstar-desk":"手动录入","claude-chat":"Claude","chatgpt-chat":"ChatGPT"}[data.app]||data.app;
  add(body,"p",[title,app,readableTime(row.occurred_at)].filter(Boolean).join(" · "),"meta");
  if(isPast(row))add(body,"small","历史版本 · 仅供回看");
  else if(statuses[row.status])add(body,"small",statuses[row.status]);
  if(excerpt){
    const text=excerpt.basis==="revision"?row.text:data.messages.find(m=>m.id===excerpt.message_id)?.text;
    if(!text || Array.from(text).slice(excerpt.start,excerpt.end).join("")!==excerpt.text)
      throw Error("原话范围已变更，请重新查找。");
    add(body,"small",(excerpt.basis==="revision"?"本次更正":"原消息")+" · 第 "+(excerpt.start+1)+"–"+excerpt.end+" 字 · "+attribution(excerpt));
    add(body,"p",excerpt.text,"excerpt");
  }
  if(row.attribution==="user_corrected"){
    add(body,"h3","本人更正 · 版本 "+row.version);add(body,"p",row.text);
    add(body,"small","下方保留最初的原文，内容可能与更正不同。");
  }
  const selection=data.adoption||row;
  const adopted=selection.attribution==="adopted_assistant" && selection.action==="adopt";
  if(adopted && Number.isInteger(selection.start) && Number.isInteger(selection.end)){
    const original=data.messages.find(m=>m.id===selection.message_id && m.speaker==="assistant");
    if(!original || selection.id!==row.id || selection.source_id!==row.source_id ||
       selection.message_id!==row.message_id ||
       Array.from(original.text).slice(selection.start,selection.end).join("")!==selection.text)
      throw Error("采纳范围已变更，请重新查找。");
    add(body,"h3",data.disposition?"本人当时采纳的部分":"本人采纳的部分");
    identifyEvidence(add(body,"p",selection.text,"excerpt"),selection);
    if(data.confirmation){
      if(data.confirmation.id!==selection.change_evidence?.message_id || data.confirmation.speaker!=="user")
        throw Error("采纳依据已变更，请重新查找。");
      const pair=identifyEvidence(add(body,"section","","confirmation"),selection.change_evidence);
      add(pair,"h3","本人采纳时的原话");
      add(pair,"small",readableTime(data.confirmation.occurred_at));
      add(pair,"p",data.confirmation.text);
    }else if(!selection.change_evidence)add(body,"small","本人在资料库中标记采纳，没有对应的对话确认。");
    if(data.disposition){
      const later=data.disposition;
      if(!data.confirmation || later.speaker!=="user" || !["retracted","superseded"].includes(later.status))
        throw Error("变更依据已变更，请重新查找。");
      const change=identifyEvidence(add(body,"section","","disposition"),later);
      add(change,"h3",later.status==="retracted"?"本人后来撤回了这项决定":"本人后来更改了这项决定");
      add(change,"small",readableTime(later.occurred_at));
      add(change,"p",later.text);
    }
    add(body,"small","下方是助手的完整原话。其余内容的采纳情况需要分别核对。");
  }
  for(const m of data.messages){
    add(body,"h3",speakerOf(m));
    identifyEvidence(add(body,"p",m.text,"original-message"),{source_id:data.source_id,message_id:m.id});
  }
  for(const w of data.work||[]){
    add(body,"h3",w.label||({file_version:"文件快照",commit:"代码提交"})[w.kind]||"工作记录");add(body,"p",w.ref);
    if(w.git){add(body,"p",w.git.project_folder,"meta");add(body,"code",w.git.command_in_project);}
    previewSnapshot(body,data.source_id,w);
    if(w.snapshot)button(body,"保存工作快照（"+w.snapshot.size+" 字节）",()=>saveSnapshot(data.source_id,w));
  }
  if(data.locator?.kind==="url"){const link=add(body,"a","在原聊天中打开");link.href=data.locator.value;link.target="_blank";link.rel="noopener noreferrer";}
  if(data.locator?.kind==="command")add(body,"p",data.locator.value,"meta");
  const described=["user_corrected","user_stated"].includes(row.attribution) && row.stance!=="unconfirmed";
  const reason=row.reason && !row.reason.startsWith("User requested ") ? row.reason : described ? "" : attribution(row);
  if(reason)add(body,"p",reason,"meta");
  if(!readOnly && !progressReader.active && map.direction_enabled && !el("asof").value && data.messages.length){
    const open=button(body,"这段对话还有哪些空白？",async()=>{
      open.disabled=true;open.textContent="正在核对这段会话…";
      const source_id=row.source_id;
      if(map.progress_enabled){
        el("detail").close();
        return progressReader.open(source_id);
      }
      const result=await api("direction",{source_id});
      if(!open.isConnected || !el("detail").open)return;
      open.remove();
      review(add(body,"section","","interpretation"),source_id,result);
    });
  }
  if(row.change_evidence && !data.confirmation){
    const follow=button(body,adopted?"查看本人采纳时的原话":"查看导致变更的原文",async()=>{
      follow.disabled=true;
      const basis=await api("source",sourceRef(row.change_evidence));
      if(!follow.isConnected || !el("detail").open)return;
      for(const msg of basis.messages){
        if(msg.id!==row.change_evidence.message_id || (adopted && msg.speaker!=="user"))continue;
        add(body,"h3",(adopted?"采纳依据 · ":"变更依据 · ")+speakerOf(msg));
        add(body,"small",readableTime(msg.occurred_at));
        add(body,"p",msg.text);
      }
    });
  }
  if(row.version>1 && row.kind!=="source_passage"){
    const timeline=button(body,"看版本变化",async()=>{
      timeline.disabled=true;
      const fresh=indexMap(await api("overview"));
      if(!timeline.isConnected || !el("detail").open)return;
      if(!exactEdition(fresh,row))throw Error("当前来源不可用，请刷新。");
      const versions=[...fresh.editions.get(row.id).values()].sort((a,b)=>a.version-b.version);
      const history=add(body,"ol","","versions");
      for(const v of versions){
        const li=add(history,"li");
        const state=statuses[v.status] || (v.version===fresh.latest.get(row.id).version?"最新记录":"历史版本");
        add(li,"small",[readableTime(v.recorded_at),"版本 "+v.version,actions[v.action],state].filter(Boolean).join(" · "));
        add(li,"p",v.text);
        if(v.reason && !v.reason.startsWith("User requested "))add(li,"p",v.reason,"meta");
      }
      history.scrollIntoView({block:"nearest"});
    });
  }
  if(readOnly || el("asof").value || row.kind==="source_passage" || row.truncated || isPast(row)){
    el("detail").showModal();return;
  }
  if(row.status!=="superseded" && row.status!=="retracted"){
    button(body,"更正",async()=>{const text=prompt("更正后的内容",row.text);if(!text?.trim())return;await edit(row,"replace",text);});
    button(body,"撤回",async()=>{if(confirm("从当前知识中撤回这条记录？"))await edit(row,"retract");});
  }
  if(canUndo(row))button(body,"撤销上次变更",()=>edit(row,"undo"));
  button(body,"调整主题",async()=>{const text=prompt("主题，可用 / 表示子主题",row.topic);if(text)await edit(row,"retopic",text);});
  el("detail").showModal();
}
async function edit(row,action,text=""){
  await api("correct",{item_id:row.id,action,text,expected_version:row.version});
  el("detail").close();await refresh();
  el("status").textContent=({replace:"已更正，原话保留在依据中。",retract:"已撤回。",undo:"已撤销上次变更。",retopic:"已调整主题。"})[action];
}
function markCues(paragraph,row){
  if(!row.reading_cues?.length || paragraph.textContent!==row.text)return;
  const chars=Array.from(row.text),fragment=document.createDocumentFragment();
  let cursor=0;
  for(const {kind,start,end} of row.reading_cues){
    if(!Number.isInteger(start)||!Number.isInteger(end)||start<cursor||end<=start||end>chars.length||
        !["reason","condition"].includes(kind))return;
    fragment.append(chars.slice(cursor,start).join(""));
    const mark=add(fragment,"mark",chars.slice(start,end).join(""),"cue-"+kind);
    mark.title=kind==="reason"?"原文中的理由或目的措辞":"原文中的条件措辞";
    cursor=end;
  }
  fragment.append(chars.slice(cursor).join(""));
  paragraph.replaceChildren(fragment);
}
function evidenceLine(parent,ref,label,text,buttonText){
  const line=add(parent,"div","","decision-evidence");
  const caption=add(line,"small",label);
  if(ref.occurred_at)add(caption,"time",ref.occurred_at.slice(0,10));
  const span=add(line,"p",text);
  markCues(span,ref);
  if(text.length>160){
    const fold=add(line,"details");
    add(fold,"summary","展开整段");
    fold.append(span);
  }
  button(line,buttonText,()=>detail(ref,{readOnly:true,label}));
}
function changeHistory(div,row){
  for(const ref of row.exception_evidence||[]){
    const exception=exactEdition(map,ref);
    if(exception?.status==="active" && !isPast(exception))
      evidenceLine(div,exception,"例外条件",exception.text,"查看例外原话");
  }
  const observation=row.context_evidence;
  if(observation?.text && !row.text.includes(observation.text)){
    const label=(observation.speaker==="user"?"当时的记录":"当时的对话")+" · 相邻内容，因果待核对";
    evidenceLine(div,observation,label,observation.text,"查看当时的原话");
  }
  const prior=(row.predecessor_evidence||[]).map(ref=>exactEdition(map,ref)).filter(Boolean);
  const uncertain=row.kind==="needs_confirmation";
  for(const previous of prior){
    const label=uncertain?"可能涉及的旧决定":"之前的决定";
    const who=previous.attribution==="adopted_assistant"?" · 已采纳的助手建议":
      previous.attribution==="user_corrected"?" · 本人曾更正":"";
    evidenceLine(div,previous,label+who,previous.text,"查看之前的原话");
  }
}
function entry(parent,row,{summary=false}={}){
  const div=identifyEvidence(add(parent,"section","","entry"),row);
  const earlier=isPast(row);
  const current=row.status==="active" && !earlier;
  const marked=current && decision(row) && !row.basis;
  const caption=add(div,"small","","caption");
  if(marked){
    div.classList.add("decision");
    if(row.kind==="needs_confirmation")div.classList.add("unresolved");
    const change=row.kind==="decision_change";
    const badge=row.kind==="needs_confirmation"?"待核对":change?"变更记录":
      el("asof").value?"当时有效":row.predecessor_evidence?.length?"变更后":"现行";
    add(caption,"strong",badge);
  }
  const topic=summary && row.topic!=="Conversation"?row.topic:"";
  const kind=marked && row.kind==="needs_confirmation"?"":kinds[row.kind]||"原文";
  add(caption,"span",[topic,kind,(row.occurred_at||"").slice(0,10),attribution(row),"版本 "+row.version]
    .filter(Boolean).join(" · "));
  if(earlier)add(div,"small"," · 历史版本");
  else if(statuses[row.status])add(div,"small"," · "+statuses[row.status]);
  if(row.practice==="self_report")add(div,"small"," · 实践自述，未核实表现");
  const readable=row.kind==="work"?workReader.workText(row):row.display||row.text;
  const statement=add(div,"p",readable+(row.truncated?"…":""),"statement");
  markCues(statement,row);
  if(marked && row.kind==="needs_confirmation")add(div,"p","还不能确定这次变更指向哪项决定。","meta");
  const paired=row.attribution==="adopted_assistant" && row.action==="adopt" && row.change_evidence;
  const evidence=button(div,paired?(row.disposition?"查看采纳与后来的变更":"查看建议与采纳原话"):"查看依据",()=>detail(row));
  identifyEvidence(evidence,row);
  evidence.setAttribute("aria-haspopup","dialog");
  if(map.compare_enabled && row.anchors){
    for(const a of row.anchors){
      const span=Array.from(row.text).slice(a.start,a.end).join("");
      if(!span)continue;
      if(row.anchors.length>1)add(div,"p",span,"excerpt");
      button(div,"找相关经历",()=>compare({item_id:a.id,expected_version:a.version}));
    }
  }else if(map.compare_enabled && (["user_stated","user_corrected","adopted_assistant"].includes(row.attribution)
      || (row.stance==="unconfirmed" && row.attribution==="archived_user_turn"))
      && !["work","quote","assistant","question","retirement","status_change","decision_change","needs_confirmation"].includes(row.kind)
      && !row.temporal_status && (!row.status || row.status==="active")
      && !map.topics.some(t=>t.changes.some(r=>r.id===row.id && r.version===row.version))){
    button(div,"找相关经历",()=>compare({item_id:row.id,expected_version:row.version}));
  }
  if(marked)changeHistory(div,row);
}
async function compare(args){
  dateRevision++;
  workReader.leave();
  el("result").replaceChildren();el("status").textContent="正在核对两处来源…";
  const data=await api("compare",args), parent=el("result");
  el("title").textContent="经历对照";
  if(data.status==="source_only"){
    if(data.basis==="decision_history"){
      map=indexMap(await api("overview"));
      el("title").textContent="核对决定变化";
      el("status").textContent="仅展示已记录的变化和原话，供你核对。没有生成新推断或建议。";
      for(const ref of data.hints){
        const row=exactEdition(map,ref);
        if(!row || row.status!=="active" || row.kind!==ref.kind ||
            row.validity!==ref.validity || !decision(row) || isPast(row)){
          throw Error("记录已变更，请刷新后重新对照。");
        }
        entry(parent,row,{summary:true});
      }
      button(parent,"返回地图",refresh);
      return;
    }
    el("title").textContent="原文线索";
    el("status").textContent=data.basis==="semantic_lead"?"模型找出一条可能相关的原话。两段经历是否可比，还需你核对。":
      data.hints?.length?"本次未生成对照。以下仅按原文匹配，各条之间的联系尚未核实。":"本次未生成对照，也没找到匹配的原文。可换几个词查找。";
    for(const row of data.hints||[])entry(parent,row);
    if(map.discovery_enabled && data.hints?.length){
      el("status").textContent="这些原话可能有关，尚无足够依据解释联系。可核对理由，也可以跳过。";
      button(parent,"跳过",refresh);
    }
    button(parent,"返回地图",refresh);return;
  }
  if(!data.comparison){
    el("status").textContent="没有足够依据把两段经历放在一起。仍可用「查找」查看原文。";
    button(parent,"返回地图",refresh);return;
  }
  el("status").textContent="一次待核的比较 · 不会写入已确认联系";
  if(map.discovery_enabled){
    const basis={shared_text:"原话中的共同表述",grounded_contrast:"根据原话的理由和条件所作的对照"};
    el("status").textContent=(basis[data.basis]||"本地模型推断")+" · 待核对，不写入知识地图";
  }
  const pair=add(parent,"div","","pair");
  for(const row of data.items)entry(pair,row);
  const note=add(parent,"section","","interpretation");
  add(note,"h2",data.comparison.application?"两段经历的联系 · 系统推断":"如果用到这次");
  add(note,"p",data.comparison.detail);
  if(data.comparison.application){
    add(note,"h3","如果用到这次");
    add(note,"p",data.comparison.application,"application");
    add(note,"h3","还要核实");
  }
  add(note,"p",data.comparison.boundary,"meta");
  button(note,"质疑这组对照",()=>{
    note.replaceChildren();
    add(note,"h2","两处原话可以分开看");
    add(note,"p","这次已去掉推断，原有记录没有改变。可以打开各自的依据，核对说话人、时间和当时的限制。");
    button(note,"返回地图",refresh);
  });
  button(note,"跳过",refresh);
  if(map.discovery_enabled)button(note,"换个问题继续",()=>{
    el("query").focus();el("query").select();
  });
}
el("recollect").onclick=()=>{
  const query=el("query").value.trim();
  if(!query){el("query").focus();el("status").textContent="先写下今天遇到的问题。";return;}
  dateRevision++;
  workReader.leave();
  const body=el("result");body.replaceChildren();
  el("title").textContent="先试着回想";
  el("status").textContent="这里的草稿不会保存或发送。也可以直接展开。";
  const prompt=add(body,"section","","interpretation");
  add(prompt,"h2",query);
  add(prompt,"p","当时想解决什么？你为什么那样做？如果换一个条件，决定会变吗？");
  const draft=add(prompt,"textarea");
  draft.setAttribute("aria-label","临时回想草稿");
  draft.autocomplete="off";draft.spellcheck=false;draft.rows=4;
  button(prompt,"展开原话与依据",async()=>{
    const copy=draft.value;
    await compare({query});
    if(copy && el("result").childElementCount){
      const own=document.createElement("details");el("result").prepend(own);
      add(own,"summary","对照刚才的回想");add(own,"p",copy);
    }
  });
  button(prompt,"跳过",refresh);
  draft.focus();
};
el("compare").onclick=()=>{
  const query=el("query").value.trim();
  if(!query){el("status").textContent="先写下当前问题，或在一条记录旁点「找相关经历」。";el("query").focus();return;}
  compare({query}).catch(fail);
};
function activeRows(data=map){return data.topics.flatMap(t=>[...t.ideas,...t.questions,...t.contextual,...t.passages]);}
function endpoints(rows,edge){
  return ["left","right"].map(side=>rows.find(row=>
    row.id===edge[side+"_id"] && row.version===edge[side+"_current"]));
}
function section(parent,label,ordered,summary=false){
  if(!ordered.length)return;
  add(parent,"h2",label);
  for(const row of ordered.slice(0,5))entry(parent,row,{summary});
  if(ordered.length>5){
    const more=add(parent,"details");add(more,"summary","其余 "+(ordered.length-5)+" 条");
    for(const row of ordered.slice(5))entry(more,row,{summary});
  }
}
function showDecisions(choices){
  active=null;
  const parent=el("result");
  el("title").textContent="决定与变化";
  const settled=[],pending=[],changes=[];
  for(const row of choices){
    if(row.kind==="needs_confirmation")pending.push(row);
    else if(row.kind==="decision_change" || row.status!=="active")changes.push(row);
    else settled.push(row);
  }
  const dated=el("asof").value;
  const counts=[(dated?"当时":"现行")+" "+settled.length+" 项"];
  if(pending.length)counts.push("待核对 "+pending.length+" 项");
  if(changes.length)counts.push("变更记录 "+changes.length+" 条");
  el("status").textContent=(dated?"截至 "+dated+" · 只读 · ":"")+counts.join(" · ");
  section(parent,dated?"当时的做法":"现在的做法",settled,true);
  section(parent,"尚未确定",pending,true);
  section(parent,"变化与撤回",changes,true);
}
function show(topic){
  dateRevision++;
  active=topic;el("status").textContent="";const parent=el("result");parent.replaceChildren();
  const data=map.topics.find(t=>t.topic===topic);
  el("title").textContent=topic==="Conversation"?"对话":topic||"知识地图";
  if(!data){add(parent,"p","本项目暂时没有已整理的内容。可以在已连接的聊天中继续工作，或导入已选会话。");return;}
  for(const [key,label] of [["ideas","当前理解"],["questions","未解决的问题"],["contextual","分歧与适用条件"],["changes","变化与撤回"],["passages","系统归类的原文摘录"]]){
    section(parent,label,[...data[key]].reverse());
  }
  const rows=activeRows();
  const links=(map.relations||[]).map(r=>[r,...endpoints(rows,r)])
    .filter(([,a,b])=>a&&b&&(a.topic===topic||b.topic===topic));
  if(links.length)add(parent,"h2","已确认联系");
  for(const [r,a,b] of links){const block=add(parent,"div","","section");button(block,a.text,()=>detail(a));add(block,"small",r.reason);button(block,b.text,()=>detail(b));}
}
async function refresh(){
  dateRevision++;
  progressReader.suspend();
  workReader.suspend();
  el("body").replaceChildren();
  el("candidates").hidden=Boolean(el("asof").value);
  el("result").replaceChildren();el("topics").replaceChildren();
  el("status").textContent="正在核对可见的记录…";el("decisions").hidden=true;
  const initial=active===undefined && !workReader.active && !progressReader.active &&
    !el("asof").value && !location.search;
  const {landing,...overview}=await api("overview",initial?{landing:true}:{});
  el("status").textContent="";
  map=indexMap(overview);
  const openProgress=progressReader.configure(map);
  const openWork=workReader.configure(map) && !openProgress &&
    (workReader.active || (active===undefined && map.workspace_home!==false));
  el("compare").hidden=!map.compare_enabled;
  el("recollect").hidden=!(map.discovery_enabled && map.compare_enabled);
  el("query").placeholder=map.compare_enabled?"找回决定与理由，或输入问题对照经历":"找回一个决定、依据或问题";
  function branches(parent,tree,path=""){
    for(const [name,children] of Object.entries(tree)){
      const full=path?path+" / "+name:name;
      const t=map.topics.find(row=>row.topic.split("/").map(s=>s.trim()).join(" / ")===full);
      if(t){
        const topic=button(parent,name==="Conversation"?"对话":name,()=>{progressReader.leave();workReader.leave();active=t.topic;return refresh();});
        if(!openWork && !openProgress && active===t.topic)topic.setAttribute("aria-current","page");
      }else add(parent,"h3",name);
      if(Object.keys(children).length)branches(add(parent,"div","","section"),children,full);
    }
  }
  const choices=[...map.latest.values()].filter(row=>decision(row) && (
    row.status==="active" || (row.status==="retracted" && row.action==="retract")))
    .sort((a,b)=>Date.parse(b.occurred_at)-Date.parse(a.occurred_at));
  const changed=choices.some(row=>row.predecessor_evidence?.length || row.exception_evidence?.length || row.kind==="needs_confirmation" ||
    row.kind==="decision_change" || row.version>1);
  el("decisions").hidden=!choices.length;
  if(openWork || openProgress){
    active=undefined;
    el("decisions").removeAttribute("aria-current");
    branches(el("topics"),map.tree);
    return openProgress?progressReader.resume():workReader.resume(landing);
  }
  if(!map.topics.some(t=>t.topic===active)){
    active=choices.length && (changed || active===null)?null:map.topics[0]?.topic||"";
  }
  branches(el("topics"),map.tree);
  if(active===null){
    el("decisions").setAttribute("aria-current","page");
    showDecisions(choices);
  }else{
    el("decisions").removeAttribute("aria-current");
    show(active);
  }
}
el("decisions").onclick=()=>{progressReader.leave();workReader.leave();active=null;refresh().catch(fail);};
el("search").onsubmit=event=>{event.preventDefault();search(false).catch(fail);};
el("plain").onclick=()=>search(true).catch(fail);
function searchEntries(parent,rows){
  // Only the evidence join supplies these roles. No guessing from adjacent
  // search hits or topic names. Keep every item's source and edit controls.
  const labels={proposal:"助手提出，本人采纳",confirmation:"本人确认",context:"助手在建议后的原话",
                disposition:"本人后来的变更"};
  const parts=rows.filter(r=>Object.hasOwn(labels,r.choice_part));
  const changed=parts.some(r=>r.choice_part==="disposition");
  let story;
  for(const row of rows){
    if(!parts.includes(row)){
      entry(parent,row);
      continue;
    }
    if(!story){
      story=add(parent,"section","","choice-story");
      add(story,"h2",changed?"当时的选择与后来的变更":"这项建议是怎样采纳的");
      story.setAttribute("aria-label",story.firstElementChild.textContent);
      for(const role of ["proposal","context","confirmation","disposition"]){
        const part=parts.find(r=>r.choice_part===role);
        if(!part)continue;
        const group=add(story,"div","","choice-part");
        add(group,"h3",labels[role]);
        entry(group,part);
      }
    }
  }
}
async function search(plain){
  progressReader.leave();
  const query=el("query").value;
  if(map.workspace_enabled && !query.trim()){
    el("status").textContent="先写下想找的内容，或直接从工作全貌浏览。";
    el("query").focus();return;
  }
  dateRevision++;
  const prior=plain?{}:workReader.followup();
  if(plain)workReader.park();else workReader.leave();
  const result=el("result");
  result.replaceChildren();
  el("status").textContent="正在查找…";
  const data=await api("recall",{query,mode:"pull",...(plain?{plain:true}:{...prior,check_editions:true})});
  if(!plain && data.workspace && map.workspace_enabled){
    workReader.answer(query,data.workspace,prior);
    return;
  }
  // Only link versions against the current authorization. A query opting
  // out of memory returns above, without an extra overview request.
  const decisions=data.items.filter(decision);
  if(decisions.some(row=>needsLinkedHistory(map,row)) && !checkedOnPage(map,decisions,data.checked_editions)){
    map=indexMap(await api("overview"));
    for(const row of decisions){
      if(!sameEdition(map,row) || (row.status==="active" && isPast(row))){
        throw Error("记录或可见范围已变更，请刷新后再查。");
      }
    }
  }
  el("title").textContent="查找结果";el("status").textContent=data.items.length+" 条";
  if(map.workspace_enabled)workReader.invite(result,query);
  searchEntries(result,data.items);
  button(result,"返回地图",refresh);
}
el("candidates").onclick=async()=>{
  if(el("asof").value)return;
  progressReader.leave();
  workReader.leave();
  const revision=++dateRevision,body=el("result");
  body.replaceChildren();el("title").textContent="候选联系";el("status").textContent="";
  try{
    const data=await api("candidates");
    if(!data.relations.length){add(body,"p","当前没有候选联系。");return;}
    // A different client can edit an endpoint while this page stays open.
    // Never attach a new consent ID to the old text cached in the map.
    const rows=activeRows(await api("overview"));
    for(const r of data.relations){
      const pair=endpoints(rows,r);
      if(!pair.every(Boolean)){
        el("status").textContent="部分记录或选区已改变，请重新查看候选联系。";
        continue;
      }
      const section=add(body,"section","","entry");
      for(const row of pair)button(section,row.text,()=>detail(row));
      add(section,"p",r.reason);
      for(const [label,value] of [["确认联系",true],["忽略",false]])button(section,label,async()=>{
        if(revision!==dateRevision || el("asof").value || !section.isConnected)return;
        for(const control of section.querySelectorAll("button"))control.disabled=true;
        await api("decide",{relation_id:r.id,confirm:value});
        await refresh();
      });
    }
  }catch(e){fail(e);}
};
el("close").onclick=()=>el("detail").close();
el("detail").onclose=()=>el("body").replaceChildren();
el("refresh").onclick=()=>refresh().catch(fail);
el("asof").onchange=()=>{
  dateRevision++;map={topics:[]};
  progressReader.reset();
  workReader.reset();active=undefined;
  if(el("detail").open)el("detail").close();
  el("body").replaceChildren();el("status").textContent="";el("title").textContent="知识地图";
  refresh().catch(fail);
};
access.start();
