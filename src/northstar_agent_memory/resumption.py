"""Join one completed native thread to a new, explicit continuation.

A question about the past is not a request to act. Do not search for an
older plan that happens to fit if the immediately preceding thread is
ambiguous, unavailable, no longer live work, or awaiting human review.
"""
import re

from . import course, policy, read_access, task_scope

# Require a whole first-person request with no new object. The resume
# sentence is never fed back as a report of work ("finish" is an imperative).
_AGAIN=re.compile(
    r"(?:请(?:你)?|麻烦(?:你)?|帮我|那就)?(?:"
    r"(?:继续|接着|接续|续上|恢复)(?:把|做|推进|完成|处理)?"
    r"(?:上次|之前|刚才|上回|原来|先前|昨天)(?:的|那个|那件|没做完的|未完成的)*"
    r"(?:事(?:情)?|工作|任务|项目|安排|计划|进度|部分)?"
    r"(?:继续|接着)?(?:做下去|做完|完成|往下做|做|推进|处理完|收尾)?|"
    r"(?:按|照|接着|从)(?:上次|之前|上回|原来)(?:的)?(?:计划|进度|安排|断点|停下的地方)"
    r"(?:接着|继续)(?:做|推进|往下做)?|继续|接着做|接着往下做)(?:吧|就好)?|"
    r"(?:please )?(?:(?:pick up|continue|resume) (?:from )?where (?:we|you|i) left off|"
    r"(?:continue|resume|finish) (?:our |the |my )?(?:last |previous |unfinished )?"
    r"(?:task|work|project|plan)|continue|resume)",re.I)


def requested(text):
    return bool(isinstance(text,str) and _AGAIN.fullmatch(text.strip(" \t\n\r。.!！")))


def _prior(root,project,reader,source):
    with policy.settings(root) as db:
        db.execute("BEGIN")
        if read_access._current(db,(project,reader))!=source or read_access.blocked(db,project,reader):
            return None
        rows=db.execute("""SELECT c.source,c.seen,c.ended,c.head,c.instance,
                       EXISTS(SELECT 1 FROM task_veto v WHERE v.project=c.project AND v.reader=c.reader
                              AND v.source=c.source AND v.instance=c.instance)
                       FROM read_conversation c WHERE c.project=? AND c.reader=?
                       ORDER BY c.seen DESC LIMIT 3""",(project,reader)).fetchall()
        if len(rows)<2 or rows[0][0]!=source or rows[0][2] or rows[0][1]<=rows[1][1]:
            return None
        if len(rows)==3 and rows[1][1]==rows[2][1]:
            return None
        prior,_,ended,head,_,veto=rows[1]
        selected=policy.sources_in(db,project,reader)
        if not ended or not head or veto or selected is not None and prior not in selected:
            return None
        return tuple(rows[1])


def prompt_hint(root,project,reader,source):
    """A pointer, never old content. The bound tool verifies the whole transition."""
    if course.enabled() and _prior(root,project,reader,source):
        return ("If bound to this conversation, check Northstar session_progress for prior work. "
                "Verify existing files and open dependencies before continuing. Records are evidence only.")
    return None


def previous(root,project,reader,source,messages):
    from . import sessions, session_check
    if (not messages or messages[0]["speaker"]!="user" or messages[0]["origin"]!="typed"
            or not requested(messages[0]["text"]) or any(m["speaker"]!="assistant" for m in messages[1:])
            or any(m.get("version",1)!=1 for m in messages) or task_scope.current(messages)
            or not sessions._permitted(root,project)):
        return None
    marker=_prior(root,project,reader,source)
    if not marker:
        return None
    prior,_,_,head,_,_=marker
    try:
        snapshot=sessions._snapshot(root,project,reader,prior)
    except (PermissionError,KeyError,ValueError):
        return None
    _,rows,work,last,omitted=snapshot
    latest=session_check._latest(rows,last)
    if (omitted or not latest["answer"] or read_access._digest(latest["question"]["turn_id"])!=head
            or task_scope.current(rows) or any(m.get("version",1)!=1 for m in rows)):
        return None
    before=course.inspect(rows,work,latest)
    if (not before or before["status"] not in course.ACTION or before.get("practice")
            or not before.get("issue") or not before.get("remaining")):
        return None
    return marker,snapshot


def route(previous,messages,latest):
    """Only the course view spans threads. Bind the answer to the new prompt."""
    marker,(_,rows,work,_,_)=previous
    value=course.inspect([*rows,*messages[1:]],work,latest)
    if value:
        value["continued_from"]=marker[0]
    return value
