"use strict";

// This view re-asks the ordinary work reader. All temporary selections live in
// its in-memory navigation state and disappear on a new search or permission reset.
const traceReader=(()=>{
  const initial=()=>({goal:null,include:[],exclude:[],pool:false});
  const apps={"chatgpt-chat":"ChatGPT","claude-chat":"Claude","northstar-desk":"手动录入"};
  const day=row=>(row.occurred_at||row.recorded_at||"").slice(0,10);
  const source=row=>apps[row.app]||row.app;
  const byline=row=>[row.by,day(row),source(row),row.source_title==="未命名记录"?"":row.source_title]
    .filter(Boolean).join(" · ");
  function request(state){
    const args={};
    if(state.goal)args.trace_goal=state.goal;
    if(state.goal && state.carry)args.trace_focus=true;
    if(state.include.length)args.trace_include=state.include;
    if(state.exclude.length)args.trace_exclude=state.exclude;
    if(state.pool)args.trace_pool=true;
    return args;
  }
  function lines(trace){
    return [...(trace.timeline||[]),...(trace.points||[]).flatMap(p=>[p.goal,...p.observations])];
  }
  function allRows(trace){
    return [...lines(trace),...(trace.pending||[]),...(trace.choices||[]),...(trace.pool||[])];
  }
  async function inspect(row,args){
    // Re-resolve both the question and the selected edition. A cached text
    // fragment or a different work with the same title is not a source.
    const check=await api("workspace",args);
    const now=check.trace && allRows(check.trace).find(r=>
      ["id","text","source_id","message_id","version","actor","historical","corrected"]
        .every(k=>row[k]===r[k]));
    if(!now)throw Error("记录或归属已变化，请刷新后重新核对。");
    const fresh=indexMap(await api("overview"));
    if(!fresh.workspace_enabled)throw Error("工作视图已关闭，请刷新。");
    map=fresh;
    const record={...now,id:now.item_id};
    const edition=record.id && exactEdition(fresh,record);
    const canEdit=now.editable && check.can_update && !now.historical && !el("asof").value;
    if(canEdit && (!edition || (now.full_text && edition.text!==now.full_text)))
      throw Error("这条记录已有更新，请刷新后核对。");
    const label=[now.historical?"历史记录":now.label,now.by].filter(Boolean).join(" · ");
    await detail(edition||{...record,id:null,kind:"source_passage"},{readOnly:!canEdit,label});
  }
  function render(parent,trace,view,args,load,home){
    const state=view.trace,review=trace.mode==="review";
    const manual=Boolean(state.goal || state.include.length || state.exclude.length);
    const included=new Set(lines(trace).map(r=>r.id));
    const wrap=add(parent,"section","","trace-view");
    if(trace.ignored?.length){
      const note=add(wrap,"p","有 "+trace.ignored.length+" 条选择已不可用。请重新核对本次范围。","trace-gap");
      note.setAttribute("role","alert");
    }
    el("title").textContent=state.pool?"选择本次依据":review?"对照最初的构想":"找到想核对的事";
    const action=(node,name,fn)=>{
      const b=button(node,name,fn);b.className="work-action";return b;
    };
    function change(next){
      view.trace=next;
      return load();
    }
    function choose(row){
      return change({...initial(),goal:row.id});
    }
    function adjust(row,include){
      const next={...state,goal:state.goal||trace.selected,pool:false,carry:false};
      for(const key of ["include","exclude"])next[key]=state[key].filter(id=>id!==row.id);
      if(include!==null)next[include?"include":"exclude"].push(row.id);
      return change(next);
    }
    function controls(node,row,allowChoose=false){
      if(row.actor!=="user" || row.historical)return;
      const chosen=row.id===trace.selected || row.id===state.goal;
      if(allowChoose && !chosen)action(node,"以此为起点",()=>choose(row));
      if(!review || chosen)return;
      if(state.exclude.includes(row.id) || state.include.includes(row.id))
        action(node,"撤销本次调整",()=>adjust(row,null));
      else{
        const inside=included.has(row.id);
        action(node,inside?"本次移出":"本次纳入",()=>adjust(row,!inside));
      }
    }
    function original(node,row){
      const open=action(node,row.actor==="artifact"?"查看产物":"查看原话",()=>inspect(row,args()));
      open.title=byline(row);
    }
    function line(node,row,style=""){
      const entry=add(node,"div","","trace-row "+style);
      entry.dataset.role=row.role;
      if(row.historical)entry.classList.add("trace-past");
      const caption=add(entry,"div","","trace-meta");
      add(caption,"strong",row.historical?"历史 · "+row.label:row.label);
      add(caption,"small",byline(row));
      const words=add(entry,"div","","trace-copy");
      add(words,"p",row.text);
      const links=add(entry,"div","","trace-refs");
      original(links,row);
      if(style==="trace-candidate")controls(links,row,true);
      else if(style==="trace-pending")controls(links,row);
      if(row.why && style!=="trace-candidate")add(words,"small",row.why);
      return entry;
    }
    function toolbar(){
      const bar=add(wrap,"div","","trace-toolbar");
      if(state.pool)action(bar,"返回核对",()=>change({...state,pool:false}));
      else action(bar,review?"改选或缩小范围":"从所有记录中找",()=>change({...state,pool:true}));
      if(manual)action(bar,"清除本次选择",()=>change(initial()));
      action(bar,"浏览工作目录",home);
      if(!state.pool)add(bar,"small",manual?"只调整本次核对":"可查 "+trace.total+" 条线索");
    }
    function pool(){
      toolbar();
      add(wrap,"p","可从未被识别为目标的发言开始。调整只用于这次核对，原件和已有联系不变。","trace-note");
      const rows=trace.pool||[];
      const filters=add(wrap,"div","","work-filters trace-filters");
      const find=add(filters,"input");find.placeholder="筛选原话或来源名称";
      find.type="search";find.autocomplete="off";find.setAttribute("aria-label",find.placeholder);
      function select(name,choices){
        const field=add(filters,"select");field.setAttribute("aria-label",name);
        add(field,"option",name).value="";
        for(const [k,v] of choices)add(field,"option",v).value=k;
        field.onchange=filter;
        return field;
      }
      const values=fn=>[...new Set(rows.map(fn).filter(Boolean))].sort().map(v=>[v,v]);
      const sourceFilter=select("所有来源",values(source));
      const month=select("所有月份",values(r=>day(r).slice(0,7)).reverse());
      const order=select("按时间查看",[["early","最早在前"],["recent","最近在前"]]);
      const scope=select("所有线索",[["inside","已用于本次核对"],["outside","未用于本次核对"]]);
      const count=add(wrap,"small","","trace-count");count.setAttribute("role","status");
      const list=add(wrap,"div","","trace-list");
      find.oninput=filter;
      function filter(){
        list.replaceChildren();
        const term=find.value.trim().toLocaleLowerCase();
        // A name and its requirement may be different sentences of the same
        // message. Only use the fragments returned to this reader.
        const origin=r=>JSON.stringify([r.source_id,r.message_id]);
        const hits=new Set(rows.filter(r=>term &&
          [r.text,r.source_title,r.by].filter(Boolean).join(" ").toLocaleLowerCase().includes(term)));
        const sameMessage=new Set([...hits].filter(r=>r.message_id).map(origin));
        const subset=rows.filter(r=>(!sourceFilter.value || source(r)===sourceFilter.value) &&
          day(r).startsWith(month.value) && (!scope.value || (scope.value==="inside")===included.has(r.id)) &&
          (!term || hits.has(r) || sameMessage.has(origin(r))));
        if(order.value)subset.sort((a,b)=>(a.occurred_at||"").localeCompare(b.occurred_at||"")*(order.value==="recent"?-1:1));
        count.textContent="找到 "+subset.length+" 条 · 当前可查看 "+rows.length+" 条";
        if(!subset.length)add(list,"p","当前条件下没有线索。可以清空筛选，或返回工作目录。");
        let shown=0;
        function batch(){
          for(const row of subset.slice(shown,shown+10)){
            const entry=line(list,row,"trace-candidate");
            if(term && !hits.has(row))add(entry.firstChild,"small","同条发言");
            const label=trace.selected===row.id?"本次起点":state.exclude.includes(row.id)?"本次已移出":
              state.include.includes(row.id)?"本次已纳入":included.has(row.id)?"已用于核对":"";
            if(label)add(entry.firstChild,"small",label,"trace-mark");
          }
          shown+=10;
          if(subset.length>shown){
            const more=action(list,"继续查看（余 "+(subset.length-shown)+" 条）",()=>{
              more.remove();
              const at=shown;batch();
              list.children[at].querySelector("button").focus();
            });
          }
        }
        batch();
      }
      filter();
    }
    if(state.pool){pool();return;}
    const head=add(wrap,"div","","trace-heading");
    add(head,"h2",trace.headline);
    if(trace.message)add(head,"p",trace.message);
    toolbar();
    if(!review){
      for(const row of trace.choices||[])line(wrap,row,"trace-candidate");
      if(!trace.choices?.length && trace.pending?.length)
        for(const row of trace.pending.slice(0,4))line(wrap,row,"trace-candidate");
      return;
    }
    const shown=new Set();
    if(state.carry && trace.focus && trace.selected){
      const focus=trace.focus;
      const where=add(wrap,"section","","trace-followup");
      const hits=lines(trace).filter(r=>focus.evidence.includes(r.id) && !r.historical);
      if(focus.kind==="correction")hits.sort((a,b)=>(a.role==="approach")-(b.role==="approach"));
      const name={reason:"当时的理由",observation:"尝试与结果",correction:"后来的更正",gap:"待核对",origin:"原来的要求"};
      add(where,"small","继续核对 · "+focus.title);
      if(name[focus.kind] && focus.kind!=="origin"){
        add(where,"h2",name[focus.kind]);
        if(!hits.length)add(where,"p","没有找到直接依据。可以改选或查找遗漏的记录。","trace-gap");
        for(const row of hits){
          if(shown.has(row.id))continue;
          line(where,row,"trace-focus");
          shown.add(row.id);
          if(shown.size>=2)break;
        }
      }
    }
    for(const [i,point] of trace.points.entries()){
      const block=add(wrap,"section","","trace-point");
      const goal=add(block,"div","","trace-goal");
      add(goal,"span",String(i+1),"trace-index");
      const goalText=add(goal,"div");
      add(goalText,"h3",point.goal.text);
      const picked=!state.carry && state.goal===point.goal.id;
      add(goalText,"small",(picked?"你选的起点 · ":"")+byline(point.goal),picked?"trace-mark":"");
      original(goal,point.goal);
      shown.add(point.goal.id);
      for(const row of point.observations){
        if(row.historical)continue;
        line(block,row,"trace-observation");
        shown.add(row.id);
      }
      if(point.gap)add(block,"p",point.gap,"trace-gap");
    }
    const history=trace.timeline.filter(r=>!shown.has(r.id));
    if(history.length){
      const steps=add(wrap,"section","","trace-stages");
      add(steps,"h2","做法与经过");
      for(const row of history)line(steps,row);
    }
    if(trace.pending?.length){
      const aside=add(wrap,"details","","trace-unresolved");
      add(aside,"summary","另有 "+trace.pending.length+" 条待核对，未算入判断");
      aside.ontoggle=()=>{
        if(!aside.open || aside.childElementCount>1)return;
        for(const row of trace.pending)line(aside,row,"trace-pending");
      };
    }
    action(wrap,"查找遗漏的记录",()=>change({...state,pool:true}));
  }
  return {initial,request,render};
})();
