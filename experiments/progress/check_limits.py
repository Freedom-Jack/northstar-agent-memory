import sys,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'src'))
from northstar_agent_memory import session_check
def r(i,t,is_user):
    return dict(source_id='science',id=f'n-{i}-{is_user}',origin='typed' if is_user else 'assistant_output',
       turn_id=f't-{i}',speaker='user' if is_user else 'assistant',text=t,version=1)
def one(last,answer='我可以帮你处理这件事。',extra=()):
    turns=['我的目标是让第一次来参观的人在两分钟内独自找到矿石标本。同一组十个人逐版测试。',
           'A 版实测，十人里有三人在两分钟内自己找到矿石标本。',
           'B 版还是这十人，两分钟内有九人独立找到标本。',
           'C 版按相同办法实测，成功 7/10。',
           'D 版相同条件实测，4/10 人找到了。',*extra,last]
    rows=[]
    for i,x in enumerate(turns):
        rows.append(r(i,x,True))
        if i!=len(turns)-1 or answer:
            rows.append(r(i,answer if i==len(turns)-1 else '我已看到。',False))
    result=session_check.inspect(rows,[],rows[-1]['id'])
    s=result['state']
    return dict(question=last,extra=extra,answer=answer,status=s['status'],timing=s['timing'],task=s.get('task_only'),
          advice=(result.get('suggestion')or{}).get('action'),goal=(s.get('goal')or{}).get('text'),
          trial=(s.get('trials')or{}).get('status'))
cases=[
    one('矿石标本的字可以改大一点吗？'),
    one('换个话题，能帮我写一封请假信吗？'),
    one('插个问题，酵母粉和泡打粉有什么不同？'),
    one('我想先把报销单填完，抬头怎么写？'),
    one('暂停提醒，我想自己试试。下一处字体是多大？'),
    one('我这次不要你整理交接材料了，可以直接把字体加大吗？'),
    one('请不要换会话。字号还能调大吗？'),
    one('能不能只说一下字体大小？'),
    one('这次先不做这个了，替我把请假信翻译成英文好吗？'),
    one('换一个任务，帮我写个出差总结好吗？'),
    one('再改大一点呢？',extra=['暂停所有建议。']),
    one('再改大一点呢？',answer=None),
    one('再改大一点呢？',extra=['本次不再整理材料。']),
    one('再改大一点呢？',extra=['如果可以的话，请先让我一直做字体研究，不要切换。']),
    one('再改大一点呢？',extra=['我已经放弃了原来的目标，改为让学生看清每一个字。']),
]
d=Path(__file__).parent
files=['trajectory','trials','session_check','sessions','connectors/hooks']
sha={n:hashlib.sha256((root/'src/northstar_agent_memory'/f'{n}.py').read_bytes()).hexdigest() for n in files}
with Path(sys.argv[1]).open('x',encoding='utf8') as out:
    json.dump(dict(sha=sha,cases=cases),out,ensure_ascii=False,indent=2)
for i,e in enumerate(cases):print(i,e['question'],e['status'],e['timing'],e['advice'])
