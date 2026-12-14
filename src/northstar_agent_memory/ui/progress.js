"use strict";

// A review is scoped to one conversation. No transcript, answer, choice or offer
// is put in browser storage or encoded in a link.
const progressReader=(()=>{
  let launch=new URLSearchParams(location.search).get("progress")==="1";
  let view=null, offer=null, expiry=null;
  const host={"chatgpt-chat":"ChatGPT","claude-chat":"Claude","northstar-desk":"手动录入"};
  const statusNames={paused:"已暂停",deep_dive:"按你的要求继续深入",exploring:"正在探索",declined:"已拒绝",
    cancelled:"目标已取消",uncertain:"当前意图待确认",unavailable:"无法完整核对这段会话",
    unconfirmed:"当前目标待确认",no_goal:"尚未找到明确的整体目标",superseded:"目标已调整"};
  const kindNames={measured:"实测",untested:"未测",subjective:"主观感受",different:"不同任务",uncertain:"条件待核"};
  const roleNames={conflict:"答复与记录有出入",preference:"个人偏好",feedback:"相关反馈",decision:"当时的决定"};
  const levels={unseen:"未见记录",discussed:"讨论过",demonstrated:"看过示范",attempted:"本人尝试",
    critique:"有待改进",revised:"本人修订",measured:"有结果记录"};

  function cancel(suggestion){
    if(!suggestion?.id || !suggestion.source_id)return;
    // keepalive permits a best-effort cancellation on closing the tab. The
    // server also owns expiry and checks the current transcript on every reply.
    const args={source_id:suggestion.source_id,offer_id:suggestion.id};
    return fetch("/api",{method:"POST",keepalive:true,headers:{
      "Content-Type":"application/json","Authorization":"Bearer "+token
    },body:JSON.stringify({name:"progress_cancel",args})}).catch(()=>{});
  }
  function consume(){
    clearTimeout(expiry);expiry=null;
    const prev=offer;offer=null;
    return prev;
  }
  function suspend(){
    cancel(consume());
    el("progress-home").hidden=true;
  }
  function leave(){
    if(!view)return;
    cancel(consume());view=null;
    el("progress-home").removeAttribute("aria-current");
    document.body.classList.remove("work-view","progress-view");
    el("skip").textContent="跳到查找";
    el("search").hidden=false;
  }
  function reset(){leave();el("progress-home").hidden=true;}
  // The shared reader clears all views, including offers, on pagehide.
  // A restored page must pass the live access check before rendering.
  function configure(overview){
    const automatic=launch;
    launch=false;
    if(!overview.progress_enabled || el("asof").value){reset();return false;}
    const nav=el("progress-home");
    nav.hidden=false;
    nav.onclick=()=>open().catch(fail);
    if(automatic)view={first:true};
    return Boolean(view);
  }
  function moveTo(node){
    node.tabIndex=-1;
    node.focus({preventScroll:true});
    node.scrollIntoView({block:"nearest"});
  }
  function focusTitle(){
    el("title").focus({preventScroll:true});
    el("title").scrollIntoView({block:matchMedia("(max-width:790px)").matches?"start":"nearest"});
  }
  function link(parent,label,action){
    const b=button(parent,label,action);
    b.className="work-action";
    return b;
  }
  function description(source){
    return [host[source.app]||source.app,source.date?.slice(0,10)].filter(Boolean).join(" · ");
  }
  function choose(parent,sources){
    const box=add(parent,"section","","run-list");
    add(box,"p",sources.length?"选择一段会话，核对起初的目标和后来做到的事。":"当前范围内没有可核对的会话。");
    for(const src of sources){
      const b=button(box,"",()=>open(src.source_id));
      add(b,"strong",src.title||"未命名会话");
      add(b,"small",description(src));
      if(src.preview)add(b,"span",src.preview,"work-folded");
    }
  }
  async function open(source_id,first=false){
    if(!map.progress_enabled || el("asof").value)return;
    dateRevision++;
    cancel(consume());
    workReader.leave();
    view={source_id};
    document.body.classList.add("work-view","progress-view");
    el("search").hidden=true;
    el("skip").textContent="跳到会话进展";
    for(const node of document.querySelectorAll("nav [aria-current]"))node.removeAttribute("aria-current");
    el("progress-home").setAttribute("aria-current","page");
    el("title").textContent="会话进展";
    el("status").textContent="正在核对当前可读的会话…";
    const parent=el("result");
    parent.replaceChildren();
    const {sources=[],enabled}=await api("progress_list");
    if(!enabled)throw Error("会话进展已关闭，请刷新。");
    const source=source_id?sources.find(r=>r.source_id===source_id):first||sources.length===1?sources[0]:null;
    if(!source){
      el("status").textContent=source_id?"原会话已不可用，请重新选择。":"";
      choose(parent,sources);
      focusTitle();
      return;
    }
    view.source_id=source.source_id;
    const report=await api("direction",{source_id:source.source_id});
    if(!report.state)throw Error("这段会话暂时无法核对，请刷新。");
    el("title").textContent=source.title||"未命名会话";
    el("status").textContent="";
    const bar=add(parent,"div","","run-bar");
    const count=report.state.diagnostics?.input_rows;
    add(bar,"small",[description(source),count?count+" 条发言":""].filter(Boolean).join(" · "));
    if(sources.length>1)link(bar,"切换会话",()=>open());
    render(parent,report);
    focusTitle();
  }

  // A progress reference can be a fragment of a corrected item, or raw
  // testimony that was never indexed for editing. Resolve it before showing
  // the full source. Only a matching, current authored edition may be edited.
  async function evidence(ref){
    const source=view?.source_id;
    if(!ref?.message_id || !source || ref.source_id!==source)return;
    const checked=await api("direction_evidence",{source_id:source,ref});
    if(!checked.text || (ref.text && checked.text!==ref.text))throw Error("原话已变化，请刷新后重新核对。");
    const fresh=indexMap(await api("overview"));
    if(!fresh.progress_enabled)throw Error("会话进展已关闭，请刷新。");
    map=fresh;
    const matches=[...fresh.latest.values()].filter(r=>r.source_id===source && r.message_id===ref.message_id &&
      r.version===ref.version && r.status==="active" && (ref.item_id?r.id===ref.item_id:r.text===checked.text) &&
      ref.speaker==="user" && ["user_stated","user_corrected"].includes(r.attribution));
    if(matches.length===1)return detail(matches[0]);
    return detail({source_id:source,message_id:ref.message_id,occurred_at:ref.occurred_at,
      version:ref.version,text:checked.text,attribution:checked.attribution},{readOnly:true});
  }
  function cite(parent,label,ref){
    if(!ref?.message_id || ref.source_id!==view?.source_id)return;
    return link(parent,label,()=>evidence(ref));
  }
  function line(parent,label,ref){
    if(!ref?.text)return;
    const block=add(parent,"div","","run-line");
    add(block,"strong",label);
    const text=add(block,"p",ref.text+(ref.truncated?"…（节选）":""));
    if(Array.from(ref.text).length>146){
      const release=link(text,ref.truncated?"展开节选":"展开全文",()=>{text.classList.remove("run-fold");release.remove();moveTo(text);});
      text.classList.add("run-fold");
      text.after(release);
    }
    cite(block,"原话",ref)?.setAttribute("aria-label","核对"+label+"原话");
  }
  function changes(parent,state){
    const history=state.history||[],limits=state.constraints||[];
    if(!history.length && !limits.length && !state.goal?.clarifications?.length)return;
    const notes=add(parent,"details","","run-notes");
    add(notes,"summary","目标与限制的变化");
    for(const row of history){
      line(notes,"原目标",row.goal);
      line(notes,row.status==="historical_change"?"曾经换任务，此条后来已被替换":statusNames[row.status]||"后来调整",row.ended_by);
    }
    for(const row of state.goal?.clarifications||[])line(notes,"补充",row);
    for(const row of limits){
      line(notes,statusNames[row.kind]||"限制",row);
      if(row.ended_by)line(notes,"解除",row.ended_by);
    }
  }
  function same(a,b){
    return Boolean(a && b && a.ref?.message_id && a.ref.message_id===b.ref?.message_id &&
      a.ref.version===b.ref.version && a.ref.start===b.ref.start && a.label===b.label);
  }
  function series(parent,trial){
    const obs=trial.observations||[];
    if(!obs.length)return;
    const block=add(parent,"section","","run-series");
    const grid=add(block,"div","","run-versions");
    if(trial.omitted)add(block,"small","另有 "+trial.omitted+" 条未列出，请对照会话原件。");
    const references=add(block,"details","","run-notes");
    add(references,"summary","各版条件与原话");
    for(const condition of trial.conditions||[]){
      line(references,"测试条件",{...condition.ref,text:condition.text});
    }
    for(const row of obs){
      const best=same(row,trial.best),latest=same(row,trial.latest);
      const label=row.label||"未命名";
      const b=button(grid,"",()=>evidence(row.ref));
      const scope=row.scope==="previous"?"原目标":"";
      const caption=[scope,latest?"最近":best?"对照":""].filter(Boolean).join(" · ");
      if(best && !latest)b.classList.add("run-benchmark");
      if(latest)b.classList.add("run-recent");
      if(latest && trial.status==="regression")b.classList.add("run-lower");
      if(latest && best)b.classList.add("run-benchmark");
      add(b,"span",label);
      if(caption)add(b,"small",caption);
      add(b,"strong",row.score||kindNames[row.kind]||"待核");
      if(row.score && row.metric)add(b,"small",row.metric);
      b.setAttribute("aria-label","核对 "+[label,row.score||kindNames[row.kind],row.metric,caption].filter(Boolean).join(" "));
      const item=add(references,"div","","run-proof");
      add(item,"strong",[label,row.metric,row.score,scope].filter(Boolean).join(" · "));
      add(item,"small",[kindNames[row.kind],row.conditions].filter(Boolean).join(" · "));
      add(item,"p",row.text||row.ref?.text||"");
      cite(item,"查看原话",row.ref);
      if(row.replaces)cite(item,"更正前的记录",row.replaces);
    }
  }
  function coverage(parent,state){
    const rows=Object.entries(state.coverage||{});
    if(!rows.length)return;
    const scope=add(parent,"section","","run-plan");
    add(scope,"h2",state.coverage_basis==="suggested"?"建议核对的范围":"按你的计划核对");
    if(state.focus_detail)add(scope,"small","最近在谈「"+state.focus_detail+"」");
    if(state.priority?.length)add(scope,"p","优先顺序 · "+state.priority.join(" → "));
    if(state.excluded?.length)add(scope,"p","暂不安排 · "+state.excluded.join("、"));
    for(const [topic,r] of rows){
      const refs=r.evidence||[];
      const item=add(scope,refs.length?"details":"div","","run-topic");
      const row=add(item,refs.length?"summary":"div","","run-topic-row");
      add(row,"strong",topic);
      add(row,"span",levels[r.level]||r.stage||"待核对");
      if(r.summary)add(row,"span",r.summary);
      for(const ref of refs)line(item,ref.role||"依据",ref);
    }
    add(scope,"small","只看本次会话里的记录。没有留下尝试的证据，不能据此判断能力。");
  }
  function course(parent,state){
    const task=state.course;
    const scope=add(parent,"section","","run-course");
    const purpose=add(scope,"div","","run-purpose");
    const stale=task.status==="changed";
    line(purpose,stale?"原目标":"整体目标",task.goal);
    for(const limit of state.constraints||[])if(!limit.ended_by)line(purpose,"当前限制",limit);
    changes(purpose,state);
    const summary=add(scope,"div","","course-summary");
    add(summary,"h2",task.headline||"整项工作的进展");
    if(task.message)add(summary,"p",task.message);
    if(task.return_to?.text && !["hold","pending","changed","complete"].includes(task.status)){
      const back=add(summary,"div","","course-return");
      if(task.return_to.text!==task.message){
        add(back,"strong","之后回补");
        add(back,"span",task.return_to.text);
      }
      cite(back,"核对回补依据",task.return_to.evidence);
    }
    const owner={user:"本人的计划",assistant:"助手提出的计划",document:"文档中的计划"};
    const basis=add(scope,"div","","course-basis");
    add(basis,"strong",(stale?"原计划待核 · ":"")+(owner[task.owner]||"当时的计划"));
    if(Number.isFinite(task.budget))add(basis,"span","剩余 "+task.budget+" 分钟","course-budget");
    if(task.spent>0)add(basis,"small","已用 "+task.spent+" 分钟");
    const plan=task.plan;
    if(plan?.kind==="document" && plan.source_id && plan.message_id){
      link(basis,"核对计划原件",()=>detail({source_id:plan.source_id,message_id:plan.message_id,
        occurred_at:plan.occurred_at},{readOnly:true,label:"计划原件"}));
    }else cite(basis,"核对计划原话",plan);
    const steps=add(scope,"ol","","course-steps");
    for(const [index,step] of (task.steps||[]).entries()){
      const row=add(steps,"li");
      const current=!stale && task.current===index;
      const next=task.next===index && ["return","broaden","revisit"].includes(task.status);
      if(current)row.setAttribute("aria-current","step");
      if(next)row.classList.add("course-next");
      const desc=add(row,"div");
      if(next||current)add(desc,"strong",next?(task.status==="revisit"?"回补":"下一项"):"当前","course-position");
      add(desc,"span",step.text);
      const label=add(row,"span",step.label||"待核对","course-label");
      if(step.priority===2)add(desc,"strong","重点","course-priority");
      if(Number.isInteger(step.effort))add(label,"small","相关答复 "+step.effort+" 次");
      if(step.requires?.length)add(label,"small","依赖第 "+step.requires.map(i=>i+1).join("、")+" 项");
      if(step.evidence){
        const who=step.evidence.speaker==="assistant"?"助手答复":"原话";
        cite(row,"核对"+who,step.evidence)?.setAttribute("aria-label","核对第 "+(index+1)+" 项"+who);
      }
    }
    const reason=add(scope,"section","","course-check");
    const seen=new Set((state.constraints||[]).filter(r=>!r.ended_by).map(r=>r.message_id));
    for(const [name,ref] of [["当时发言",task.issue],["核对记录",task.verification],
      ["修订记录",task.repair],["待核依据",task.limit]]){
      if(!ref?.text)continue;
      if(ref.message_id && seen.has(ref.message_id))continue;
      seen.add(ref.message_id);
      const actor=ref.speaker==="assistant"?"助手":ref.speaker==="user"?"本人":"";
      line(reason,[actor,name].filter(Boolean).join(" · "),ref);
    }
    add(scope,"small","只核对已记录的进展，不会启动任务。助手的说法仍需用原件验证。");
    if(state.work?.length)related(parent,{work:state.work});
  }
  function related(parent,state){
    if(state.work?.length){
      const work=add(parent,"section","","run-artifacts");
      add(work,"h2","这段会话的作品");
      for(const row of state.work){
        if(!row.id || row.source_id!==view.source_id)continue;
        const text=row.label||row.ref?.split(/[\\/]/).pop()||"工作记录";
        const b=link(work,text,()=>detail({source_id:row.source_id,message_id:row.id,
          occurred_at:row.occurred_at},{readOnly:true,label:"工作原件"}));
        add(b,"small",row.snapshot?" · 有快照":" · 查看记录");
      }
      add(work,"small","作品与会话有关。是否对应某版、是否被采纳，请核对原件。");
    }else if(state.trials)add(parent,"small","这段会话里未见可打开的作品记录。");
    const quality=state.trials?.quality||[];
    if(!quality.length)return;
    const notes=add(parent,"details","","run-notes");
    add(notes,"summary",quality.some(row=>row.kind==="conflict")?"核对有出入的答复":"查看当时的决定与反馈");
    for(const row of quality){
      const item=add(notes,"div","","run-proof");
      add(item,"strong",roleNames[row.kind]||"其他依据");
      add(item,"small",row.ref?.speaker==="assistant"?"助手答复":"本人发言");
      add(item,"p",row.text);
      if(row.note)add(item,"small",row.note);
      cite(item,"查看原话",row.ref);
    }
  }
  function ready(parent,result,reply){
    const card=add(parent,"section","","run-next");
    if(result.status==="ready" && result.handoff?.text){
      const handoff=result.handoff;
      add(card,"h2","交给新会话的材料");
      add(card,"p","先核对内容，再自行复制到新会话。这里不会发送或重启。");
      const field=add(card,"textarea");
      field.readOnly=true;field.value=handoff.text;
      field.rows=8;field.setAttribute("aria-label","交接材料");
      link(card,"全选材料",()=>{field.focus();field.select();field.scrollTop=0;});
      if(handoff.refs?.length){
        const proofs=add(card,"details","","run-notes");
        add(proofs,"summary","核对交接依据");
        for(const [i,ref] of handoff.refs.entries()){
          const row=add(proofs,"div","","run-proof");
          const author=ref.speaker==="assistant"?"助手":"本人";
          cite(row,"["+ (i+1) +"] "+author+" · 原话",ref);
          if(ref.text)add(row,"span",ref.text,"work-folded");
        }
      }
    }else if(typeof result.exercise==="string" && result.exercise){
      add(card,"h2","这次练习");
      add(card,"p",result.exercise);
    }else{
      add(card,"p",result.clarification||(reply==="先不要"?"已跳过，继续当前工作。":"没有启动。这项建议已失效，请重新核对。"));
    }
    moveTo(card);
  }
  function choice(parent,suggestion){
    if(suggestion.source_id!==view.source_id || !suggestion.id)return;
    offer=suggestion;
    const invite=add(parent,"section","","run-next");
    if(suggestion.reason)add(invite,"p",suggestion.reason);
    add(invite,"strong",suggestion.action);
    const actions=add(invite,"div","","run-actions");
    const answer=async reply=>{
      if(offer!==suggestion || !invite.isConnected || el("asof").value)return;
      const {source_id,id}=consume();
      invite.replaceChildren();
      add(invite,"small","正在核对本轮记录…");
      const result=await api("respond",{source_id,offer_id:id,reply});
      if(!invite.isConnected)return;
      invite.replaceChildren();invite.className="";
      ready(invite,result,reply);
    };
    button(actions,suggestion.kind==="coverage"?"好，开始练习":"好，准备材料",()=>answer("好")).className="work-primary";
    button(actions,"先不要",()=>answer("先不要"));
    if(Number.isFinite(suggestion.expires))expiry=setTimeout(()=>{
      if(offer!==suggestion || !invite.isConnected)return;
      cancel(consume());
      invite.replaceChildren();
      add(invite,"small","这项建议已过期，刷新可重新核对。");
    },Math.max(0,suggestion.expires*1000-Date.now()));
  }
  function render(parent,{state,suggestion}){
    const latest=state.latest||{},trial=state.trials;
    const pending=!latest.answer?.text || state.answer_pending;
    const ask=add(parent,"section","","run-answer");
    line(ask,"最近提问",latest.question);
    line(ask,"助手答复",latest.answer);
    if(pending && latest.question)add(ask,"small","尚未看到这次答复，先处理当前问题。");
    if(state.course){
      cancel(suggestion);
      course(parent,state);
      return;
    }
    const purpose=add(parent,"section","","run-purpose");
    const current=trial?.goal||state.goal;
    if(trial?.original && trial.original.text!==current?.text)line(purpose,"原目标",trial.original);
    line(purpose,"当前目标",current);
    if(statusNames[state.status])add(purpose,"strong",statusNames[state.status]);
    for(const limit of state.constraints||[])if(!limit.ended_by)line(purpose,"当前限制",limit);
    changes(purpose,state);
    if(trial)series(parent,trial);
    else coverage(parent,state);
    const permitted=state.status==="active" && !pending && !state.muted;
    const note=add(parent,"div","","run-summary");
    const seen=new Set(permitted?[suggestion?.action,suggestion?.reason]:[]);
    for(const text of [trial?.summary,trial?.reason,state.clarification,
                      permitted && state.advice,permitted && !suggestion && trial?.next]){
      if(typeof text!=="string" || !text || seen.has(text))continue;
      seen.add(text);add(note,"p",text);
    }
    if(suggestion && permitted)choice(parent,suggestion);
    else cancel(suggestion);
    related(parent,state);
    if(state.diagnostics?.omitted_feedback)add(parent,"small","有长反馈未完整纳入，请核对会话原件。");
  }
  return {get active(){return Boolean(view);},configure,reset,leave,suspend,open,cancel,
          resume:()=>open(view?.source_id,view?.first)};
})();
