"use strict";

// Only the current page owns these selections. Never put a title, question or work ID
// into a URL, browser history or local storage. All writes name fresh, versioned records.
const workReader=(()=>{
  const routeIds={home:"workspace-home",pair:"workspace-pair",links:"workspace-links"};
  const names={home:"工作全貌",pair:"对读工作",links:"已确认联系"};
  const apps={"chatgpt-chat":"ChatGPT","claude-chat":"Claude","northstar-desk":"手动录入"};
  // Present readable work names. The source dialog retains the exact artifact reference.
  function workName(label){
    const title=(label||"").replace(/\b[0-9a-f]{40}\b/gi,"")
      .replace(/(?:^|\s)(?:[^\s/\\]+[/\\])+([^\s/\\]+)/g," $1")
      .replace(/\.[a-z0-9]{1,8}(?=\s|$)/gi,"").trim();
    return title||"工作产物";
  }
  const workText=row=>workName(row.work_label||row.display||row.text);
  const day=s=>s?.slice(0,10)||"";
  const period=w=>[...new Set([day(w.first_date),day(w.date)].filter(Boolean))].join(" 至 ");
  const clearFilters=()=>({stage:"",source:"",month:"",view:""});
  const fresh=()=>({page:"home",query:"",work:null,picks:[],others:false,browse:false,filters:clearFilters(),limit:8});
  let view=null, data=null, parked=null, enabled=false;

  function suspend(){
    data=null;
    el("workspace-note").hidden=true;
    const draft=el("workspace-compose");
    if(draft){draft.close();draft.remove();}
  }
  function leave(){
    view=null;parked=null;suspend();
    document.body.classList.remove("work-view","all-topics");
    for(const id of Object.values(routeIds))el(id).removeAttribute("aria-current");
    for(const id of ["workspace-pair","workspace-links","workspace-more","plain"])el(id).hidden=true;
    el("workspace-more").setAttribute("aria-expanded","false");
    el("query").placeholder="找回一个决定、依据或问题";
  }
  function reset(){
    leave();enabled=false;el("workspace-home").hidden=true;
  }
  function configure(overview){
    if(!overview.workspace_enabled){reset();return false;}
    enabled=true;
    el("workspace-home").hidden=false;
    el("workspace-home").onclick=()=>go("home").catch(fail);
    el("workspace-pair").onclick=()=>go("pair",el("query").value.trim()).catch(fail);
    el("workspace-links").onclick=()=>go("links").catch(fail);
    el("workspace-note").onclick=compose;
    el("workspace-more").onclick=()=>{
      const visible=document.body.classList.toggle("all-topics");
      el("workspace-more").setAttribute("aria-expanded",String(visible));
      if(visible)refresh().catch(fail);
    };
    return true;
  }
  function request(){
    const args={};
    if(view.query)args.query=view.query;
    if(view.trace && view.page==="home" && !view.work)
      Object.assign(args,traceReader.request(view.trace));
    if(view.work)args.work_id=view.work;
    if(view.page==="pair" || view.browse)args.browse=true;
    if(view.picks.length===2)[args.left,args.right]=view.picks;
    if(view.others)args.include_others=true;
    return args;
  }
  async function load(move=true,landing=null){
    progressReader.leave();
    dateRevision++;
    suspend();
    el("result").replaceChildren();
    el("status").textContent="正在核对可见的记录…";
    const response=landing??await api("workspace",request());
    render(response,move);
  }
  function go(page,query=""){
    if(!enabled)return;
    parked=null;view={...fresh(),page,query};
    el("query").value=query;
    return load();
  }
  function openWork(id){
    view.work=id;view.others=false;
    return load();
  }
  function followup(){
    if(!view?.trace || !data?.trace?.selected || view.trace.pool)return {};
    const {trace_pool,...args}=traceReader.request(view.trace);
    return {...args,trace_focus:true,trace_goal:data.trace.selected};
  }
  function answer(query,response,prior={}){
    parked=null;view={...fresh(),query};
    if(prior.trace_goal && response.trace?.selected===prior.trace_goal && response.trace.focus)
      view.trace={...traceReader.initial(),goal:prior.trace_goal,carry:true,
        include:prior.trace_include||[],exclude:prior.trace_exclude||[]};
    if(response.mode==="explore")view.page="pair";
    render(response,true);
  }
  function park(){
    const prior=view;
    leave();
    if(prior)parked=prior;
  }
  function invite(parent,query){
    const choices=add(parent,"div","","work-actions");
    if(parked){
      button(choices,parked.page==="pair"?"回到对读":"回到刚才的工作",()=>{
        view=parked;parked=null;el("query").value=view.query;
        return load();
      });
    }
    button(choices,"从工作中找两份对读",()=>go("pair",query));
  }
  function focusHeading(reading=false){
    el("title").focus({preventScroll:true});
    el("title").scrollIntoView({block:reading && window.matchMedia("(max-width:790px)").matches?"start":"nearest"});
  }
  function ensureSelection(response){
    const available=new Set(response.works.map(w=>w.id));
    if(view.picks.some(id=>!available.has(id)) ||
       (view.picks.length===2 && view.picks.some((id,i)=>response.pair?.[i]?.id!==id)) ||
       (view.work && response.detail?.id!==view.work)){
      throw Error("所选工作或可见范围已变化，请刷新后重新选择。");
    }
  }
  function render(response,move){
    ensureSelection(response);data=response;active=undefined;
    const dated=el("asof").value;
    const parent=el("result");parent.replaceChildren();
    document.body.classList.add("work-view");
    for(const id of ["workspace-pair","workspace-links","workspace-more","plain"])el(id).hidden=false;
    for(const node of document.querySelectorAll("nav [aria-current]"))node.removeAttribute("aria-current");
    el(routeIds[view.page]).setAttribute("aria-current","page");
    el("workspace-note").hidden=!data.can_add || Boolean(dated);
    el("query").placeholder="用自己的话提问，或查找记得的片段";
    if(view.page==="home" && !view.work && view.query && data.trace){
      view.trace ||= traceReader.initial();
      el("status").textContent=dated?"截至 "+dated+" · 只读":"";
      traceReader.render(parent,data.trace,view,request,load,()=>go("home"));
      if(move)focusHeading(true);
      return;
    }
    delete view.trace;
    const work=view.work || (view.page==="home" && !view.browse && view.query && data.status==="ok" && data.selected);
    const selected=work && data.detail?.id===work?data.detail:null;
    const title=selected?.title || (view.query && view.page==="home"?"选择工作":names[view.page]);
    el("title").textContent=title;
    const status=[];
    if(dated)status.push("截至 "+dated+" · 只读");
    if(!selected && view.page!=="links"){
      if(data.status==="choose")status.push("可能涉及多份工作。请按目标和当时的问题选择。");
      else if(data.status==="no_match" && !data.gaps?.length)status.push("没找到足够依据。可以自己浏览，或换个问题再查。");
      else if(view.page==="home" && data.works.length)status.push("选择一份工作核对目标和结果，也可以从当时的问题找起。");
      if(data.gaps?.length)status.push(...data.gaps);
    }
    el("status").textContent=status.join("  ");
    if(selected)single(parent,selected);
    else if(view.page==="links")links(parent);
    else if(view.page==="pair" && view.picks.length===2)comparison(parent);
    else catalog(parent);
    if(move)focusHeading(Boolean(selected?.intent));
  }

  function availableLinks(){
    const byId=new Map(data.works.map(w=>[w.id,w]));
    const pairs=[];
    for(const work of data.works){
      for(const id of work.confirmed||[]){
        if(byId.has(id) && !pairs.some(pair=>pair.includes(work) && pair.includes(byId.get(id)))){
          pairs.push([work,byId.get(id)]);
        }
      }
    }
    return pairs;
  }
  function links(parent){
    const pairs=availableLinks();
    if(!pairs.length){
      add(parent,"p","还没有能在当前范围内查看的联系。选两份工作，对照原话后再决定是否确认。","work-empty");
      button(parent,"对读工作",()=>go("pair"));
    }
    for(const pair of pairs){
      const link=button(parent,"",()=>{
        view={...fresh(),page:"pair",picks:pair.map(w=>w.id)};
        return load();
      });
      link.className="work-link";
      add(link,"span",pair[0].title);
      add(link,"span","↔");
      add(link,"span",pair[1].title);
      add(link,"small","查看联系");
    }
  }
  function mark(parent,text,fn){
    const action=button(parent,text,fn);action.className="work-action";
    return action;
  }
  function controls(parent){
    const bar=add(parent,"div","","work-filters");
    const filters=view.filters;
    function choose(key,name,options){
      const select=add(bar,"select");
      select.setAttribute("aria-label",name);
      const initial=add(select,"option",name);initial.value="";
      for(const item of options){
        const [value,label]=typeof item==="string"?[item,apps[item]||item]:item;
        add(select,"option",label).value=value;
      }
      select.value=filters[key];
      if(!select.value){select.value="";filters[key]="";}
      select.onchange=()=>{
        filters[key]=select.value;view.limit=8;
        showList();
      };
      return select;
    }
    const options=key=>[...new Set(data.works.flatMap(w=>w[key]||[]).filter(Boolean))].sort();
    choose("view","浏览方式",[["questions","从问题找"],["recent","最近在前"],["early","最早在前"]]);
    choose("stage","所有阶段",options("phases"));
    choose("source","所有来源",options("sources"));
    const months=[...new Set(data.works.flatMap(w=>[w.first_date,w.date]).filter(Boolean).map(d=>d.slice(0,7)))];
    choose("month","所有月份",months.sort().reverse());
    const clear=mark(bar,"清除筛选",()=>{
      view.filters=clearFilters();view.limit=8;
      for(const select of bar.querySelectorAll("select"))select.value="";
      showList();bar.querySelector("select").focus();
    });
    const list=add(parent,"div","","work-list");
    function showList(){
      clear.hidden=!Object.values(view.filters).some(Boolean);
      list.replaceChildren();
      const {stage,source,month,view:order}=view.filters;
      const grouped=view.page==="home" && !view.query && !Object.values(view.filters).some(Boolean);
      const matches=data.works.filter(w=>
        (!grouped || !w.contained) &&
        (!stage || w.phases.includes(stage)) && (!source || w.sources.includes(source)) &&
        (!month || [w.first_date,w.date].some(d=>d?.startsWith(month))) &&
        (order!=="questions" || w.question));
      const leads=new Set(data.shortlist);
      if(order==="recent")matches.sort((a,b)=>day(b.date).localeCompare(day(a.date)));
      else if(order==="early")matches.sort((a,b)=>day(a.first_date).localeCompare(day(b.first_date)));
      else matches.sort((a,b)=>Number(leads.has(b.id))-Number(leads.has(a.id)) ||
                             Number(Boolean(b.goal))-Number(Boolean(a.goal)));
      const folded=grouped?data.works.length-matches.length:0;
      const summary=add(list,"small",matches.length+" 份工作"+(folded?" · "+folded+" 份已归入目标，可筛选查看":""),"work-count");
      summary.setAttribute("role","status");
      if(!matches.length)add(list,"p","这组条件下没有记录。试试清除筛选，或查看别的来源。","work-empty");
      for(const w of matches.slice(0,view.limit))workLine(list,w,order,view.query && leads.has(w.id));
      if(matches.length>view.limit){
        button(list,"继续查看（余 "+(matches.length-view.limit)+" 份）",()=>{
          const prior=view.limit;view.limit+=8;showList();
          list.querySelectorAll(".work-line")[prior]?.querySelector("button")?.focus();
        });
      }
    }
    showList();
  }
  function catalog(parent){
    if(!data.works.length){
      add(parent,"p","当前范围还没有可查看的工作。可从已授权会话或项目记录开始。","work-empty");
      return;
    }
    if(view.page==="pair"){
      const tray=add(parent,"section","","work-tray");
      if(view.picks.length){
        const first=data.works.find(w=>w.id===view.picks[0]);
        add(tray,"strong","已选 "+first.title);
        mark(tray,"移除",()=>{view.picks=[];return load();});
        add(tray,"small","再选一份，看看当时各自要解决什么。");
      }else{
        add(tray,"strong","先选两份工作");
        add(tray,"small","可以按当时的问题、阶段或来源找。两份都选好后再对照。");
      }
    }
    controls(parent);
  }
  function workLine(parent,w,order,possible){
    const row=add(parent,"div","","work-line");
    const open=button(row,"",()=>openWork(w.id));open.className="work-open";
    const label=add(open,"span","","work-name");
    const artifactOnly=w.phases.length===1 && w.phases[0]==="工作产物";
    add(label,"strong",artifactOnly?workName(w.title):w.title);
    add(label,"small",period(w));
    if(w.intent?.count>1)add(label,"small",w.intent.count+" 处来源");
    const brief=add(open,"span","","work-brief");
    const summary=order==="questions"?w.question:(w.goal||w.summary||w.question);
    if(w.goal && w.headline){
      row.classList.add("work-lead");
      add(brief,"strong",w.headline,"work-headline");
    }
    if(summary)add(brief,"span",artifactOnly?workName(summary):summary);
    const meta=add(brief,"small","");
    if(possible)add(meta,"span","可能有关","work-tag");
    add(meta,"span",[w.phases.slice(0,3).join("、"),w.sources.map(k=>apps[k]||k).join("、")].filter(Boolean).join(" · "));
    if(view.page==="pair"){
      const selected=view.picks.includes(w.id);
      const pick=button(row,selected?"已选":"选择",()=>{
        if(selected)view.picks=view.picks.filter(id=>id!==w.id);
        else if(view.picks.length<2)view.picks.push(w.id);
        view.others=false;
        return load();
      });
      pick.className="work-pick";pick.setAttribute("aria-pressed",String(selected));
      const ambiguous=data.works.some(other=>other.id!==w.id && other.title===w.title);
      const which=ambiguous?" · "+[period(w),w.goal||w.summary].filter(Boolean).join(" · "):"";
      pick.setAttribute("aria-label",(selected?"移除 ":"选择 ")+w.title+which);
    }else add(open,"span","›","work-chevron").setAttribute("aria-hidden","true");
  }

  const roleName={goal:"目标",revision:"目标修订",approach:"做法与理由",result:"实际记录",
    counter:"反例线索",support:"支持线索",gap:"缺少的证据",question:"当时的问题",
    artifact:"工作产物",other:"其他说法",note:"记录",prior:"过去的做法"};
  function roleOf(row){
    if(row.observation==="proposal")return row.phase||"待尝试的做法";
    const observation={assisted:"有人协助",untried:"还没试过",implementation:"已做的部分",
                       failed:"反例线索",completed:"完成记录"};
    const trial=["support","counter","result","gap"].includes(row.role) && observation[row.observation];
    return trial||roleName[row.role]||row.phase||"记录";
  }
  function summary(parent,work){
    const block=add(parent,"div","","work-judgment");
    if(work.headline)add(block,"p",work.headline);
    if(work.gaps?.length){
      const list=add(block,"ul");
      for(const gap of work.gaps)add(list,"li",gap);
    }
  }
  const pending=row=>["pending","elsewhere","excluded"].includes(row.membership);
  const belongs=row=>["auto","accepted"].includes(row.membership);
  const sourceTitle=row=>row.source_title||row.related_title;
  const referenceOf=row=>row.role==="artifact"?"查看产物":"查看原话";
  function context(parent,row){
    if(row.lead_in && !row.text?.includes(row.lead_in)){
      const lead=add(parent,"p",row.lead_in,"intent-preceding");
      lead.setAttribute("aria-label","同一发言的前文");
    }
  }
  const canAssign=row=>row.member && data?.can_update && !el("asof").value;
  async function changeMembership(work,row,action){
    if(data?.detail?.id!==work.id || !canAssign(row))return;
    for(const b of document.querySelectorAll(".intent-change"))b.disabled=true;
    el("status").textContent="正在核对记录归属…";
    const reply=await api("workspace_member",{...row.member,action});
    if(reply.status!=="ok")throw Error("归属或可见范围有变化，请刷新后再核对。");
    if(el("detail").open)el("detail").close();
    view.work=work.id;
    await refresh();
    const now=data?.detail;
    if(now?.id!==work.id || !now.intent)return;
    const updated=[...now.rows,...(now.candidates||[])].find(r=>
      r.id===row.id && r.version===row.version && r.source_id===row.source_id && r.message_id===row.message_id);
    const note=add(el("status"),"div","","intent-notice");
    const notice=action==="reset"?"已撤销归属调整":action==="accept"?"已算入这件工作":
      pending(row)?"已忽略这条线索":"已从这件工作移出";
    add(note,"span",notice+"，已重新核对。");
    if(updated && canAssign(updated) && ["accepted","excluded"].includes(updated.membership)){
      mark(note,"撤销本次调整",()=>changeMembership(now,updated,"reset")).classList.add("intent-change");
    }
    focusHeading(true);
  }
  function memberActions(parent,work,row){
    if(!canAssign(row) || data.detail?.id!==work.id)return;
    const line=add(parent,"div","","intent-actions");
    function offer(label,action){
      mark(line,label,()=>changeMembership(work,row,action)).classList.add("intent-change");
    }
    if(pending(row))offer("算入这件工作","accept");
    if(row.membership==="pending")offer("忽略","exclude");
    if(belongs(row))offer("移出这件工作","exclude");
    if(["accepted","excluded"].includes(row.membership))offer("撤销归属调整","reset");
  }
  async function inspect(work,row){
    // Re-resolve an unclassified turn too. A correction in another reader can
    // make its original words ineligible before this dialog is opened.
    const check=await api("workspace",{...request(),work_id:work.id});
    const pool=pending(row)?check.detail?.candidates:check.detail?.rows;
    const current=pool?.find(r=>["id","version","message_id","source_id","text","role","status","membership"]
      .every(k=>row[k]===r[k]));
    if(!current || check.detail.id!==work.id)throw Error("这条依据或可见范围已变，请刷新后核对。");
    const readOnly=!current.editable || !check.can_update || current.role==="other" ||
      current.kind==="source_passage" || current.status==="archive" || current.role==="artifact";
    const fresh=indexMap(await api("overview"));
    if(!fresh.workspace_enabled)throw Error("工作视图已关闭，请刷新。");
    map=fresh;
    const canonical=exactEdition(fresh,current);
    if(!readOnly && (!canonical || canonical.text!==current.text || canonical.status!==current.status))
      throw Error("这份记录已有更新，请刷新后再核对。");
    const label=pending(current)?"未纳入判断的依据":roleOf(current);
    await detail(canonical||current,{readOnly,label});
    if(!current.membership || data?.detail?.id!==work.id || !el("detail").open)return;
    const section=add(el("body"),"section","","intent-source");
    add(section,"strong",pending(current)?"未纳入这件工作":"已纳入这件工作");
    if(current.membership_reason)add(section,"p",current.membership_reason);
    if(canAssign(current) && check.can_update){
      add(section,"small","调整只影响这条记录的归属，原话会保留。");
      memberActions(section,work,current);
    }
  }
  function evidence(parent,work,row,anchor=false){
    const item=add(parent,"div","","work-evidence");
    item.dataset.role=row.role;
    const meta=add(item,"div","","work-meta");
    add(meta,"strong",roleOf(row));
    if(anchor){
      item.classList.add("work-anchor");
      add(meta,"span","联系依据","work-tag");
    }
    const who=row.role==="other" && row.speaker==="user"?"他人说法或转述":
      row.attribution==="archived_user_turn" && row.status==="archive"?"本人":
      attribution(row)||(row.speaker==="user"?"本人":"");
    const state=statuses[row.status] || (row.status==="archive"?"未核定":"");
    const byline=add(meta,"small","");
    for(const part of [day(row.occurred_at || row.recorded_at),apps[row.app]||row.app,who,state].filter(Boolean))
      add(byline,"span",part);
    const body=add(item,"div","","work-words");
    if(work.intent && sourceTitle(row)){
      add(body,"small",sourceTitle(row),"intent-caption");
    }else if(row.related_title)add(body,"small","另见 "+row.related_title,"work-related");
    context(body,row);
    const text=row.kind==="work"?workText(row):row.text||row.display||"";
    const words=add(body,"p",text);
    if(text.length>240){
      words.classList.add("work-folded");
      const more=mark(body,"展开全文",()=>{
        const folded=words.classList.toggle("work-folded");
        more.textContent=folded?"展开全文":"收起";
        more.setAttribute("aria-expanded",String(!folded));
      });
      more.setAttribute("aria-expanded","false");
    }
    identifyEvidence(item,row);
    identifyEvidence(mark(item,referenceOf(row),()=>inspect(work,row)),row);
    if(belongs(row) && (row.membership_reason || canAssign(row)) && data.detail?.id===work.id){
      const why=add(body,"details","","intent-why");
      add(why,"summary",row.membership==="accepted"?"你已归入":"为何归入这件工作");
      if(row.membership_reason)add(why,"p",row.membership_reason);
      memberActions(why,work,row);
    }
    for(const ref of row.exception_evidence||[]){
      const exception=work.rows.find(r=>r.id===ref.id && r.version===ref.version && r.status==="active");
      if(exception){
        add(body,"p","例外条件 · "+exception.text,"work-exception");
        mark(body,"查看例外原话",()=>inspect(work,exception));
      }else mark(body,"查看例外原话",()=>detail(ref,{readOnly:true,label:"例外条件"}));
    }
  }
  // Only material in rows participates in the reading order. Reviewing a
  // suggestion never copies it into this list, even briefly during an edit.
  function sequence(parent,work,compact){
    const own=work.rows.filter(r=>r.role!=="other");
    const others=work.rows.filter(r=>r.role==="other");
    const initial=own.find(r=>r.role==="goal");
    const last=role=>own.findLast(r=>r.role===role);
    // The top lines are a reading order only. Show favorable and unfavorable
    // observations separately. Keep the full timeline reachable in both views.
    const order=[initial,last("goal"),last("revision"),compact?null:last("prior"),last("approach"),
       last("counter"),last("support"),last("result"),last("gap"),last("artifact"),last("question")];
    const essential=new Set(order.filter(Boolean));
    if(!compact && own.length && own.every(row=>row.role==="artifact")){
      essential.clear();
      for(const row of own.slice(-4))essential.add(row);
    }
    const anchor=compact && data.link && own.find(r=>r.id===work.anchor_id);
    if(anchor)essential.add(anchor);
    if(!essential.size && own.length)essential.add(own.at(-1));
    const focus=new Set(compact?work.focus?.ids:[]);
    const leading=own.filter(r=>focus.has(r.id));
    const timeline=add(parent,"div","","work-timeline");
    if(work.intent && !compact){
      const core=new Set([initial,last("goal"),last("revision"),last("counter"),last("support"),
        last("gap")].filter(Boolean));
      const trial=last("result");
      if(trial && trial.observation!=="implementation")core.add(trial);
      for(const row of core)evidence(timeline,work,row);
      essential.add(own.find(r=>r.role==="approach"));
      essential.add(own.find(r=>r.observation==="proposal"));
      essential.add(last("note"));
      const history=own.filter(r=>essential.has(r) && !core.has(r));
      if(history.length)add(timeline,"h3","做法与经过","intent-stages");
      for(const row of history)evidence(timeline,work,row);
    }else{
      for(const row of new Set([...leading,...essential])){
        evidence(timeline,work,row,row===anchor);
        if(focus.has(row.id))timeline.lastElementChild.classList.add("work-match");
      }
    }
    if(own.length){
      const history=add(parent,"details","","work-history");
      add(history,"summary","按时间查看全部记录（"+own.length+"）");
      history.ontoggle=()=>{
        if(!history.open || history.childElementCount>1)return;
        for(const row of own)evidence(history,work,row);
      };
    }
    if(view.others && others.length){
      const block=add(parent,"section","","work-others");
      add(block,"h3","他人与 AI 的说法");
      add(block,"small","单独核对来源，不能据此判断本人实践的结果。");
      for(const row of others)evidence(block,work,row);
    }
  }
  function showOthers(parent,works){
    if(!view.others && !works.some(w=>w.other_count))return;
    mark(parent,view.others?"收起他人与 AI 的说法":"另看他人与 AI 的说法",()=>{
      view.others=!view.others;return load();
    });
  }
  function candidate(parent,work,row){
    const item=add(parent,"div","","intent-candidate");
    const meta=add(item,"div","","intent-origin");
    add(meta,"strong",sourceTitle(row)||"未命名记录");
    add(meta,"small",[day(row.occurred_at||row.recorded_at),apps[row.app]||row.app,attribution(row)]
      .filter(Boolean).join(" · "));
    const body=add(item,"div","","intent-quote");
    context(body,row);
    add(body,"p",row.kind==="work"?workText(row):row.text||row.display||"","work-folded");
    if(row.membership_reason)add(body,"small",row.membership_reason);
    const controls=add(body,"div","","intent-controls");
    identifyEvidence(mark(controls,referenceOf(row),()=>inspect(work,row)),row);
    memberActions(controls,work,row);
  }
  function candidateList(container,work,rows){
    const list=add(container,"div");
    const batch=5;
    let options=rows;
    let offset=0;
    if(rows.length>batch){
      const dates=[...new Set(rows.map(row=>day(row.occurred_at||row.recorded_at).slice(0,7)).filter(Boolean))];
      const sources=[...new Set(rows.map(row=>row.app).filter(Boolean))];
      const bar=add(container,"div","","work-filters");
      container.insertBefore(bar,list);
      function filter(name,values){
        const picker=add(bar,"select");
        picker.setAttribute("aria-label",name);
        add(picker,"option",name).value="";
        for(const key of values)add(picker,"option",apps[key]||key).value=key;
        picker.onchange=update;
        return picker;
      }
      const date=filter("不限月份",dates.sort().reverse());
      const source=filter("不限来源",sources);
      function update(){
        options=rows.filter(row=>(!date.value || day(row.occurred_at||row.recorded_at).startsWith(date.value)) &&
                                  (!source.value || row.app===source.value));
        list.replaceChildren();
        offset=0;more();
        if(!options.length)add(list,"p","这组条件下没有记录。可以换个来源或月份。");
      }
    }
    function more(){
      const start=offset;
      for(const row of options.slice(start,start+batch))candidate(list,work,row);
      offset=Math.min(start+batch,options.length);
      if(offset<options.length){
        const index=offset;
        const next=mark(list,"再看 "+Math.min(batch,options.length-offset)+" 条",()=>{
          next.remove();more();
          list.children[index]?.querySelector("button")?.focus();
        });
      }
    }
    more();
  }
  function reviewMembership(parent,work){
    const pool=(work.candidates||[]).filter(pending);
    if(!work.intent)return;
    const jump=add(parent.querySelector(".work-judgment"),"div","","intent-jump");
    if(work.intent.count)add(jump,"small",work.intent.count+" 处来源");
    if(!pool.length)return;
    const unresolved=pool.filter(row=>row.membership==="pending");
    const others=pool.filter(row=>row.membership==="elsewhere");
    const excluded=pool.filter(row=>row.membership==="excluded");
    const review=add(parent,"details","","intent-review");
    const label=unresolved.length?"还有 "+unresolved.length+" 条待核对":"核对其他记录";
    const toggle=add(review,"summary",label);
    mark(jump,unresolved.length?"核对线索（"+unresolved.length+"）":"找遗漏的记录",()=>{
      review.open=true;populate();
      toggle.focus({preventScroll:true});toggle.scrollIntoView({block:"start"});
    });
    review.ontoggle=populate;
    function populate(){
      if(!review.open || review.childElementCount>1)return;
      add(review,"p","以下记录没有参与上面的判断。可以查看原话，再决定是否属于同一件工作。");
      if(unresolved.length)candidateList(review,work,unresolved);
      for(const [name,rows] of [["从其他记录补入",others],["已移出或忽略",excluded]]){
        if(!rows.length)continue;
        const group=add(review,"details","","intent-subset");
        add(group,"summary",name+"（"+rows.length+"）");
        group.ontoggle=()=>{
          if(group.open && group.childElementCount===1)candidateList(group,work,rows);
        };
      }
      mark(review,"回到目标和结果",()=>{
        review.open=false;
        const summary=parent.querySelector(".work-judgment");
        summary.tabIndex=-1;summary.focus({preventScroll:true});summary.scrollIntoView({block:"start"});
      });
    }
  }
  function single(parent,work){
    const back=add(parent,"div","","work-actions");
    const returningToPair=view.page==="pair";
    mark(back,returningToPair?"回到对读":"其他工作",()=>{
      view.work=null;view.others=false;
      if(!returningToPair)view.browse=true;
      return load();
    });
    if(!view.picks.includes(work.id) && view.picks.length<2){
      mark(back,returningToPair?"选这份工作":"与另一份对读",()=>{
        view.page="pair";view.picks.push(work.id);view.work=null;view.others=false;
        return load();
      });
    }
    showOthers(back,[work]);
    summary(parent,work);
    sequence(parent,work,false);
    reviewMembership(parent,work);
    const related=availableLinks().filter(pair=>pair.some(w=>w.id===work.id));
    if(related.length){
      const actions=add(parent,"div","","work-actions");
      add(actions,"strong","已确认联系");
      for(const pair of related){
        mark(actions,pair.find(w=>w.id!==work.id).title,()=>{
          view={...fresh(),page:"pair",picks:pair.map(w=>w.id)};
          el("query").value="";return load();
        });
      }
    }
  }
  function comparison(parent){
    const pair=data.pair, link=data.link, confirmed=link?.confirmed;
    const head=add(parent,"section","","work-tray");
    add(head,"strong",confirmed?"已确认联系":"可能有关，待你核对");
    if(link && data.can_update && !el("asof").value){
      const confirmLink=button(head,confirmed?"撤销确认":"确认联系",async()=>{
        confirmLink.disabled=true;
        await api("workspace_link",{...link,confirmed:!confirmed});
        await load();
      });
      confirmLink.className="work-primary";
    }
    mark(head,"重新选择",()=>{
      view.picks=[];view.others=false;return load();
    });
    add(head,"small",link?"联系仅指两条标有“联系依据”的记录。":"当前没有可确认的两条依据，仍可分别核对。");
    const actions=add(parent,"div","","work-actions");
    mark(actions,"用上面的问题追问这两项",()=>{
      const query=el("query").value.trim();
      if(!query){
        el("status").textContent="请在查找框写下追问，再点这里。直接查找会开始新问题。";
        el("query").focus();return;
      }
      view.query=query;view.others=false;return load();
    });
    showOthers(actions,pair);
    const columns=add(parent,"div","","work-columns");
    for(const work of pair){
      const column=add(columns,"section","","work-column");
      const top=add(column,"div","","work-heading");
      add(top,"h2",work.title);
      mark(top,"换一份",()=>{
        view.picks=view.picks.filter(id=>id!==work.id);
        view.others=false;view.filters=clearFilters();return load();
      }).setAttribute("aria-label","换一份 "+work.title);
      if(work.focus?.message)add(column,"p",work.focus.message,"work-focus");
      else if(work.assessment!=="no_goal")summary(column,work);
      sequence(column,work,true);
    }
  }
  function compose(){
    if(!data?.can_add || el("asof").value || el("workspace-compose"))return;
    const dialog=add(document.body,"dialog","","work-compose");
    dialog.id="workspace-compose";
    dialog.setAttribute("aria-labelledby","workspace-add-title");
    add(dialog,"h2","添加发言").id="workspace-add-title";
    add(dialog,"p","将作为你在当前项目中的发言保存。试用时请只用虚构内容。","meta");
    const form=add(dialog,"form");
    const name=add(form,"label","工作名称（可选）");
    const title=add(name,"input");
    title.autocomplete="off";
    title.placeholder="可留空，或选择已有工作、输入新名称";
    const list=add(form,"datalist");list.id="workspace-titles";
    for(const work of data.works)add(list,"option").value=work.title;
    title.setAttribute("list",list.id);
    const words=add(form,"label","你的发言");
    const text=add(words,"textarea");
    text.required=true;text.rows=5;text.autocomplete="off";text.spellcheck=false;
    text.placeholder="今天做了什么？结果怎样？还有哪些条件没试过？";
    const bar=add(form,"div","","work-actions");
    const submit=add(bar,"button","保存并重查","work-primary");submit.type="submit";
    const cancel=button(bar,"取消",()=>dialog.close());
    dialog.onclose=()=>dialog.remove();
    dialog.oncancel=event=>{if(submit.disabled)event.preventDefault();};
    form.onsubmit=event=>{
      event.preventDefault();
      if(submit.disabled || !dialog.open || !data?.can_add || el("asof").value)return;
      if(!text.value.trim()){text.value="";text.reportValidity();return;}
      submit.disabled=cancel.disabled=true;submit.textContent="正在整理…";
      const target=!view.trace && view.page==="home" && data.detail?.intent && data.detail.id;
      api("workspace_note",{title:title.value.trim()||"未命名记录",text:text.value.trim()}).then(async saved=>{
        dialog.close();dialog.remove();
        if(!view.trace && view.page!=="pair" && (target || saved.work_id)){
          view.page="home";view.work=target||saved.work_id;
        }
        view.others=false;
        await refresh();
        el("status").textContent="已添加发言，并重新核对可见的记录。";
        if(target && saved.source_id && data?.detail?.id===target){
          const same=r=>r.source_id===saved.source_id;
          if(!data.detail.rows.some(same) && data.detail.candidates?.some(same)){
            el("status").textContent="已保存，暂未算入这件工作。可在下方核对归属。";
            mark(el("status"),"核对新记录",()=>el("result").querySelector(".intent-jump button")?.click());
          }
        }
        focusHeading(Boolean(target));
      }).catch(fail);
    };
    dialog.showModal();
    text.focus();
  }

  return {get active(){return Boolean(view);},reset,leave,suspend,configure,workText,
          resume(landing){const initial=!view;view ||= fresh();return load(false,initial?landing:null);},answer,park,invite,followup};
})();
