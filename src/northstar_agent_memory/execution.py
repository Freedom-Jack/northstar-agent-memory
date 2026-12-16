"""Local, bounded continuation. A route never expands the caller's capability."""
from dataclasses import dataclass
from time import time

from . import course, task_scope, policy, read_access, course_notice, outline


@dataclass(frozen=True)
class Job:
    label: str
    requires: frozenset = frozenset()
    weight: int = 1
    aliases: tuple[str,...] = ()


def _resolve(jobs,proposal):
    """The executor supplies accepted names. A partial text hit is insufficient."""
    if not isinstance(proposal,str):
        return None
    exact=proposal.strip()
    names={exact,outline.OUTPUT_PREFIX.sub("",exact,count=1).strip()}-{""}
    found=[i for i,job in enumerate(jobs) if names.intersection((job.label,*job.aliases))]
    return found[0] if len(found)==1 else None


def next_action(jobs,verified,allowed,*,pending=None,failed=(),route=None):
    """One admissible step. Only directly checked outputs count.

    The optional route constrains the step further. Never substitute a different
    operation when the proposal is ambiguous or depends on a reported result.
    """
    if not course.enabled():
        return None
    ready=set()
    while additions:={i for i,job in enumerate(jobs)
                      if i in verified and i not in failed and i not in ready and job.requires<=ready}:
        ready.update(additions)
    candidates={i for i,j in enumerate(jobs) if i in allowed and i not in verified and
                i not in failed and j.requires<=ready}
    if route is not None:
        if route.get("status") not in course.ACTION or route.get("veto"):
            return None
        steps=route.get("steps",())
        index=route.get("next")
        if type(index) is not int or not 0<=index<len(steps):
            return None
        step=steps[index]
        i=_resolve(jobs,step.get("text"))
        if i not in candidates:
            return None
        # Check the proposal's entire dependency chain as well as the
        # executor's graph. A reported pass is not an observed output.
        todo=list(step.get("requires",()))
        seen=set()
        while todo:
            dep=todo.pop()
            if type(dep) is not int or dep<0 or dep>=len(steps):
                return None
            if dep in seen:
                continue
            seen.add(dep)
            parent=steps[dep]
            if _resolve(jobs,parent.get("text")) not in ready:
                return None
            todo.extend(parent.get("requires",()))
        # A cycle has no starting point even when the executor independently
        # has files with these names.
        confirmed=set()
        while unlocked:={k for k in seen-confirmed if set(steps[k].get("requires",()))<=confirmed}:
            confirmed.update(unlocked)
        if seen-confirmed:
            return None
        return i
    weights=[job.weight for job in jobs]
    targets=[i for i in range(len(jobs)) if i in allowed and i not in failed and i not in verified]
    opens=course.opens_priority(candidates,weights,[j.requires for j in jobs],ready,targets)
    return course.next_ready(candidates,weights,set(),pending,opens=opens)


class Listener:
    """Adapter for an already running executor with a trusted local binding.

    Register after a paired answer. Nothing here restarts a host or dispatches
    work. The owner controls the separate grant, jobs and commit operation.
    """
    def __init__(self,root,project,reader,source,call):
        self.key=(root,project,reader,source)
        self.call=call
        self.signal=None

    def stamp(self):
        return policy.reader_versions(*self.key[:3]), read_access.pin(*self.key)

    def after_answer(self):
        self.epoch=self.stamp()
        value=self.call("project_next")
        self.signal=value if value.get("status")=="available" else None
        self.first=True
        return value

    def choose(self,jobs,verified,allowed):
        if not self.signal or self.stamp()!=self.epoch:
            return None
        state=self.call("session_progress").get("state",{})
        route=state.get("course") or {}
        original=self.signal["course"]
        latest=state.get("latest",{})
        self.route=route
        def matches(a,b):
            # The public progress view omits internal binding/recording fields.
            return bool(a and b and a.get("message_id") and all(a.get(k)==b.get(k)
                        for k in ("message_id","version","speaker","start","end","text","sha256")))
        if (time()>=self.signal["expires"] or not latest.get("answer")
                or route.get("continued_from")!=original.get("continued_from")
                or not matches(latest.get("question"),self.signal["latest"]["question"])
                or not matches(route.get("goal"),original["goal"]) or not matches(route.get("plan"),original["plan"])
                or self.first and route.get("next")!=original["next"]):
            return None
        return next_action(jobs,verified,allowed,route=route)

    def still_live(self):
        """Can the same consumer recheck a pending input? Never grant new work."""
        return bool(self.signal and time()<self.signal["expires"] and self.stamp()==self.epoch
                    and course_notice.unobstructed(*self.key,instance=self.epoch[1],
                        question_id=self.signal["latest"]["question"]["message_id"])
                    and self.stamp()==self.epoch and time()<self.signal["expires"])

    def before_write(self,i,jobs,verified,allowed):
        """Use immediately before a reversible local write. No deferred lease."""
        if self.choose(jobs,verified,allowed)!=i:
            return False
        valid=self.still_live()
        if valid:
            self.first=False
        return valid


def may_continue(requests):
    """Additional veto for an owner-launched local task. No text grants access."""
    rows=[dict(id=str(i),source_id="local",speaker="user",origin="typed",text=text)
          for i,text in enumerate(requests)]
    if task_scope.current(rows):
        return False
    for row in rows:
        speech,_,dependency=task_scope.work_request(row["text"])
        # A bare CLI invocation has no evidence about an external dependency.
        if dependency or course._SWITCH.search(speech) or course._OBSOLETE.search(speech):
            return False
    return True
