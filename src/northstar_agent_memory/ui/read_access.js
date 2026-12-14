"use strict";

// The local server chooses the reader and the list of addressable sessions.
// Nothing from a search, source, URL or browser cache can grant permission.
function readerAccess(){
  const panel=el("read-panel"),target=el("read-target"),opener=el("read-open");
  const notice=el("read-notice"),actions=el("read-actions");
  const scopes={allowed:"未暂停",turn:"本轮不读",pending:"下轮不读",session:"本会话不读",
    unresolved:"会话待确认",disabled:"已关闭"};
  const sources={all:"可读",limited:"部分来源",none:"无授权来源"};
  const timing={
    turn:"收到本轮结束通知后自动解除。若有多轮同时进行，须等受限的轮次都结束。",
    pending:"收到下一轮结束通知后自动解除。",
    session:"收到对应的会话结束通知或你手动恢复时解除，重开页面仍有效。",
    unresolved:"无法确认会话或轮次，已保守停读。需要手动恢复。",
    disabled:"项目或读者的读取开关已关闭，请在原设置处恢复。",
    allowed:"所选范围没有单独的停读限制。"
  };
  let state=null,serial=0,changing=false,timer,confirmation=null;
  function name(item){
    return item.id==="*" && item.scope==="session"?"整个绑定暂停":scopes[item.scope];
  }
  function duration(item){
    return item.id==="*" && item.scope==="session"?
      "整个绑定暂停到你手动恢复，重开页面仍有效。":timing[item.scope];
  }
  function selected(){
    return state?.targets.find(item=>item.id===target.value);
  }
  function choices(){
    const current=selected();
    target.disabled=changing;
    for(const b of actions.children)b.disabled=changing;
    if(!current)return;
    const binding=current.id==="*",scope=current.scope;
    const canPause=scope==="allowed" || scope==="turn" || scope==="pending";
    el("read-turn").hidden=!!confirmation || binding || scope!=="allowed";
    el("read-turn").textContent=current.active?"本轮不读":"下一轮不读";
    el("read-session").hidden=!!confirmation || !canPause;
    el("read-session").textContent=binding?"暂停整个绑定":"本会话不读";
    el("read-resume").hidden=!!confirmation || scope==="allowed" || scope==="disabled";
    el("read-confirm").hidden=el("read-cancel").hidden=!confirmation;
    const limitedElsewhere=!state.readable && scope==="allowed";
    el("read-when").textContent=limitedElsewhere?
      "此项未单独暂停。仍有其他范围停读，请切换范围核对。":duration(current)+(binding?
      (state.targets.length===1?" 尚无已登记的会话。":" 也可在上方单独选择一个会话。"):
      scope==="allowed"?(current.active?" 本轮正在进行。":" 当前没有进行中的轮次。"):"");
  }
  function paint(next,noticeText){
    const old=state,prior=target.value;
    state=next;
    const limited=!next.readable,whole=next.targets[0];
    const effective=next.scope==="session" && whole.scope==="session"?whole:next;
    const title=limited?name(effective):sources[next.sources] || "按授权";
    opener.disabled=false;
    opener.dataset.limited=String(limited || next.sources==="none");
    opener.textContent="读取权限 · "+title;
    el("read-stop").hidden=!limited;
    el("vault").hidden=limited;
    el("read-manage").hidden=!limited;
    el("read-retry").hidden=true;
    el("read-title").textContent=title;
    el("read-reason").textContent="本页已停止提供资料。"+duration(effective);
    el("read-summary").textContent="本项目 · 读者 "+next.reader+" · "+title+
      (limited?"。本页也已停读。":"。")+
      (next.sources==="none"?"尚未授权任何来源，恢复读取也不会扩大权限。":
        next.sources==="limited"?"只可读取已选来源。":"");
    const route=el("read-route");
    const mode={recall:"按问题回顾",independent:"独立思考",normal:"普通提问"}[next.route?.mode];
    const paused=limited && next.route?.mode!=="independent";
    route.hidden=paused || next.sources==="none" || !mode || !next.route?.reason;
    route.textContent=route.hidden?"":"当前问题 · "+mode+"。"+next.route.reason+
      (limited?" 已停读，仍可使用这次提供的内容。":" 现有授权范围不变。");
    target.replaceChildren();
    for(const item of next.targets){
      const label=item.id==="*"?"整个绑定":item.label;
      const status=item.id==="*" && item.scope==="session"?"暂停":scopes[item.scope];
      add(target,"option",label+" · "+status).value=item.id;
    }
    const affected=next.targets.find(item=>item.scope!=="allowed");
    const retain=prior && next.targets.some(item=>item.id===prior) && (panel.open || !affected);
    target.value=retain?prior:affected?.id || (next.targets.length===2?next.targets[1].id:"*");
    confirmation=null;
    notice.textContent=noticeText || (old && panel.open?"范围已变化，请重新核对。":"");
    choices();
    if(limited && !panel.open && old?.readable)el("read-manage").focus();
  }
  function discard(){
    // Also invalidate all pending requests, page grants, comparison picks,
    // local drafts, history dialogs and hidden source/snapshot text.
    fail(new Error(""));
    el("query").value="";
    el("vault").hidden=true;
  }
  function unknown(){
    state=null;confirmation=null;
    discard();
    if(panel.open)panel.close();
    target.replaceChildren();
    el("read-summary").textContent=notice.textContent=el("read-when").textContent="";
    el("read-route").textContent="";el("read-route").hidden=true;
    opener.disabled=true;
    opener.textContent="读取权限 · 未知";
    el("read-title").textContent="暂时无法确认读取权限";
    el("read-reason").textContent="旧资料已从页面移除。请重新核对，若连接已关闭，请从 Northstar 重新打开。";
    el("read-stop").hidden=el("read-retry").hidden=false;
    el("read-manage").hidden=true;
  }
  function valid(data){
    return data && typeof data.revision==="string" && data.revision &&
      typeof data.readable==="boolean" && data.readable===(data.scope==="allowed") &&
      Object.hasOwn(scopes,data.scope) && Array.isArray(data.targets) && data.targets[0]?.id==="*" &&
      data.targets.every(item=>typeof item.id==="string" && item.id && Object.hasOwn(scopes,item.scope) &&
        (!data.readable || item.scope==="allowed"));
  }
  // Only the most recent check may update the page. Commands use the revision
  // the user actually saw and are never retried, even after a lost response.
  async function sync(command=null,rejected=null){
    if(changing)return;
    const id=++serial;
    clearTimeout(timer);
    if(command){
      changing=true;
      choices();
      discard();
      notice.textContent="正在核对并应用…";
    }
    try{
      let {response,data}=await request(command?"read_control":"read_status",command||{},
        AbortSignal.timeout(command?5000:2200));
      if(id!==serial)return;
      let message="";
      if(command && !response.ok){
        message="未能应用，范围可能已变化。请核对当前状态后重试。";
        ({response,data}=await request("read_status",{},AbortSignal.timeout(2200)));
      }else if(command){
        message=command.action==="resume"?
          (data.readable?"已恢复所选范围。来源权限保持不变。":"已处理所选范围。仍有其他限制，本页继续停读。"):
          "已应用停读设置。";
      }
      if(id!==serial)return;
      if(!response.ok || !valid(data) || (rejected===data.revision && data.readable))
        throw Error("无法确认权限");
      const changed=state?.revision!==data.revision || state.readable!==data.readable || data.sources!==state.sources;
      changing=false;
      if(changed || command || data.scope!==state.scope || JSON.stringify(data.route)!==JSON.stringify(state.route) ||
         JSON.stringify(data.targets)!==JSON.stringify(state.targets)){
        if(changed && state && !command)discard();
        paint(data,message);
        if(data.readable && (changed || command))refresh().catch(fail);
        if(panel.open && command)target.focus();
      }
    }catch{
      if(id===serial)unknown();
    }finally{
      if(id===serial){
        changing=false;
        if(!document.hidden)document.body.classList.remove("read-checking");
        if(state && !document.hidden)timer=setTimeout(()=>sync(),1250);
      }
    }
  }
  function recheck(){
    if(changing)return;
    const rejected=state?.revision;
    state=null;
    discard();
    sync(null,rejected);
  }
  function open(){
    if(!state || changing)return;
    panel.showModal();
    target.focus();
    sync();
  }
  function reset(){
    confirmation=null;
    notice.textContent="";
    choices();
  }
  function change(action){
    if(!selected() || changing || !panel.open)return;
    sync({expected_revision:state.revision,target:target.value,checkpoint:selected().checkpoint,action});
  }
  function start(){
    opener.onclick=el("read-manage").onclick=open;
    el("read-close").onclick=()=>panel.close();
    el("read-retry").onclick=()=>sync();
    panel.onclose=target.onchange=reset;
    el("read-turn").onclick=()=>change("turn");
    el("read-session").onclick=()=>change("session");
    el("read-resume").onclick=()=>{
      if(!selected() || changing)return;
      confirmation={expected_revision:state.revision,target:target.value,checkpoint:selected().checkpoint,action:"resume"};
      notice.textContent=target.value==="*"?"只解除整个绑定的暂停。不会解除各会话的独立限制。":
        "只解除所选会话的停读限制。其他会话和来源权限不变。";
      choices();
      el("read-cancel").focus();
    };
    el("read-cancel").onclick=()=>{reset();el("read-resume").focus();};
    el("read-confirm").onclick=()=>{if(panel.open && confirmation)sync(confirmation);};
    // A background tab may be frozen by the browser. Mask it until a new
    // check completes, without throwing away an authorized draft on tab switch.
    function cover(){
      clearTimeout(timer);
      document.body.classList.add("read-checking");
    }
    document.addEventListener("visibilitychange",()=>document.hidden?cover():sync());
    document.addEventListener("freeze",cover);
    document.addEventListener("resume",()=>{if(!document.hidden)sync();});
    window.addEventListener("pagehide",()=>{
      serial++;clearTimeout(timer);changing=false;state=null;confirmation=null;
      if(panel.open)panel.close();
      discard();
    });
    window.addEventListener("pageshow",event=>{if(event.persisted)sync();});
    sync();
  }
  return {start,recheck,revision:()=>!changing && state?.readable && state.revision};
}
