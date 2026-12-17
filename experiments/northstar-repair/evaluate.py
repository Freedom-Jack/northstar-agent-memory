"""Real encrypted stores and product delivery, replaying exact synthetic requests without network."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import *


def ids(rows):
    return [r["source_id"] for r in rows]


def stable(value):
    """Synthetic stores assign fresh write times and passage IDs. Validate derived digests before normalizing."""
    if isinstance(value,list):
        return [stable(item) for item in value]
    if not isinstance(value,dict):
        return value
    cleaned={k:stable(v) for k,v in value.items() if k not in ("recorded_at","item_id")}
    if "goal" in value and value.get("goal") and "hash" in value:
        goal=json.dumps(value["goal"],ensure_ascii=False,sort_keys=True).encode()
        assert hashlib.sha256(goal).hexdigest()==value["version"]
        cleaned["version"]=digest(cleaned["goal"])
    return cleaned


def primary(root,p,card):
    msg,=lab.call(root,p,"source",source_id=card["source_id"],message_id=card["message_id"])["messages"]
    assert msg["origin"]=="typed" and msg["speaker"]==card["speaker"]=="user"
    assert card["version"]==1 and card["basis"]=="message" and card["occurred_at"]==msg["occurred_at"]
    assert msg["text"][card["start"]:card["end"]]==card["text"]
    return {k:v for k,v in card.items() if k not in ("scope","id","recorded_at")}


def evidence(suite,tmp):
    cases=read(HERE/"audit/s2-knowledge.json")["results"]
    answer={}
    for key,root,p,packet,guard in stimuli(suite,tmp):
        ref=read(HERE/"runs"/suite/(key+".json"))["hash"]
        response=read(SAVED/(ref+".json"))["answer"]
        q=packet["data"]["q"]
        pool=comparison.evidence_pool(root,p,{},"owner")
        by_text={r["text"]:r for r in pool}
        anchor=by_text[q] if packet["data"]["mode"]=="anchor" else None
        rows=[by_text[t] for i,a,t in packet["data"]["rows"]]
        want=["a","b"] if suite=="prefix" else cases.get(key,{}).get("want",[])
        rank=ids(analogy.ranked(rows,anchor,response))
        strict=analogy.resolve(rows,anchor,response)
        with patch.object(CodexExec,"complete",recorded) as mock:
            if suite in {"full","prefix"}:
                result=lab.call(root,p,"compare",**options(pool,key,q,anchor and anchor["source_id"]))
                if anchor:
                    assert not result["comparison"] and not result["items"] and len(result.get("hints",[]))<=1
                else:
                    assert result==strict,(key,result,strict)
            else:
                assert reasoning.interpret(root,p,"compare",packet,guard)==response
                result=strict
        shown=[primary(root,p,v) for v in result["items"]]
        found=ids(shown)
        expected=want+([anchor["source_id"]] if anchor else [])
        if suite=="prefix":
            assert all(item["stance"]=="unconfirmed" for item in shown)
        if result["comparison"]:
            assert result["comparison"]["status"]=="hypothesis" and len(shown)==2
        hints=[primary(root,p,v) for v in result.get("hints",[])]
        answer[key]=dict(hash=ref,question=q,want=want,anchor=anchor and anchor["source_id"],
                         hints=hints,correct_hint=bool(hints) and ids(hints)==want,
                         window=ids(rows),rank=rank,raw_rank=response["rank"],offered=response["show"],
                         status=result["status"],shown=shown,comparison=result["comparison"],
                         hit_one=bool(set(rank)&set(want)),hit_all=bool(want) and set(want)==set(rank),
                         correct_sources=sorted(found)==sorted(expected))
    return answer


def conversation_results(suite,tmp):
    results={}
    ids_run=sorted(f.stem for f in (HERE/"runs"/suite).glob("*.json"))
    for key,root,p,packet,guard in stimuli(suite,tmp,ids_run):
        ref=read(HERE/"runs"/suite/(key+".json"))["hash"]
        messages=sessions._messages(root,p,"r","main")[1]
        response=read(SAVED/(ref+".json"))["answer"]
        def review():
            return sessions.review(root,p,"r","main",practice=suite=="practice")
        def reply(offer,words):
            return sessions.respond(root,p,"r","main",offer["id"],words)
        with patch.object(CodexExec,"complete",recorded):
            report=review()
            offer=report["suggestion"]
            record=dict(hash=ref,status=report["state"]["status"],goal=report["state"]["goal"],
                        version=report["state"]["goal_version"],current=report["state"]["current_topic"],
                        stage=report["state"]["current_stage"],controls=report["state"]["constraints"],
                        shadow=(progress.resolve(messages,response,requested=False)["suggestion"]
                                if suite=="goal" else None),suggestion=None)
            if offer:
                assert "exercise" not in offer
                record["suggestion"]={k:offer[k] for k in ("reason","target","action")}
                with patch.object(CodexExec,"complete",side_effect=AssertionError("second inference on response")):
                    assert sessions.respond(root,p,"r","other",offer["id"],"好")["status"]=="stopped"
                    record["accepted"]=reply(offer,"行，开始吧")
                    assert record["accepted"]==dict(exercise=response["exercise"],status="started")
                    assert reply(offer,"好")["status"]=="stopped"
                second=review()["suggestion"]
                record["refused"]=reply(second,"先不用，换个方向。")
                assert record["refused"]["status"]==reply(second,"好")["status"]=="stopped"
            results[key]=record
        print(suite,key,record["status"],(offer or {}).get("target",""),flush=True)
    return results


def run():
    results={}
    with tempfile.TemporaryDirectory(prefix="ns-replay-") as tmp:
        for suite in ("ideal","narrow","full","prefix","goal","practice"):
            saved=Path(tmp)/suite
            if suite in ("goal","practice"):
                results[suite]=conversation_results(suite,saved)
            else:
                results[suite]=evidence(suite,saved)
                for k,v in results[suite].items():
                    print(suite,k,v["status"],v["rank"],v["correct_sources"],flush=True)
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if not __debug__:
        raise RuntimeError("assertions required")
    results=run()
    if args.out:
        dump(args.out,results)
    else:
        assert stable(results)==stable(read(HERE/"delivery-final.json"))
        print("All delivery records match.")
