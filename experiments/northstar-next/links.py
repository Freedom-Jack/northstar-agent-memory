"""Candidate generation and reading surfaces. No labels are read here."""
from collections import Counter
import math
import json
import re
import shutil
from lab import project_at, ingest, active, call, timed
from inference import read, compact
from northstar_agent_memory.retrieval import rank, tokens


def source(row, n, titled=True):
    sid, title, text, *kind = row
    who = kind[0] if kind else "user"
    turns = [(n, "assistant" if who == "adopt" else who, text)]
    if who == "adopt":
        turns.append((n+1,"user","我明确采纳你的整条建议。"))
    return sid, title if titled else "", turns


def plain(text):
    return re.sub("^我(?:认为|决定)", "", text)


def terms(text):
    # BM25 with term frequencies; share Northstar's English/CJK token vocabulary.
    all_terms = tokens(text)
    return Counter({k:text.casefold().count(k) for k in all_terms})


def bm25(query, documents):
    counts = {k:terms(v) for k,v in documents.items()}
    df = Counter(token for c in counts.values() for token in c)
    n = len(counts)
    avg = sum(c.total() for c in counts.values()) / n
    q = tokens(query)
    return {k:sum(math.log(1+(n-df[t]+0.5)/(df[t]+0.5))*c[t]*2.2 /
                  (c[t]+1.2*(0.25+0.75*c.total()/avg)) for t in q & c.keys())
            for k,c in counts.items()}


def retrieve(query, cards, articles=False, tags=None):
    tag = lambda k: (" " + " ".join(tags[k][s] for s in ("idea","keys"))) if tags else ""
    docs = {k:v["topic"] + " " + plain(v["text"]) + tag(k) for k,v in cards.items()}
    q = plain(query[2]) + tag(query[0])
    scores = bm25(q,docs)
    if articles:
        groups = {t:" ".join(docs[k] for k,v in cards.items() if v["topic"] == t)
                  for t in sorted({v["topic"] for v in cards.values()})}
        related = bm25(q, groups)
        scores = {k:s + 0.5*related[cards[k]["topic"]] for k,s in scores.items()}
    return [k for k in sorted(docs,key=lambda k:(-round(scores[k],8),k)) if scores[k]>0][:2]


def note(card, tag=None, split=False):
    # Same source, same generated content. Rendering/serialization is the only change.
    info = {**card}
    if tag:
        info.update({k:tag[k] for k in ("idea","limit")})
    if split:
        return info
    text = "[{id} · {date} · {topic} · {author} · v{version}] {text}".format(**info)
    if tag:
        text += " 提炼（待核）" + info["idea"] + "。边界：" + (info["limit"] or "未说明")
    return text


def tags_from(folder):
    return {x["id"]:x for name in ("archive","incoming")
            for x in json.loads((folder / (name+".json")).read_text(encoding="utf-8"))["answer"]["rows"]}


def run(folder, saved, times):
    archive, incoming = read("archive.json"), read("incoming.json")
    tags = tags_from(saved)
    assert set(tags) == {r[0] for r in archive + incoming}
    root, project, _ = project_at(folder)
    sources = [source(r,10*i) for i,r in enumerate(archive)]
    timed(times,"archive_maintenance",ingest,root,project,sources)
    home = call(root,project,"overview")
    visible = active(home)
    ids = {r["id"]:r["source_id"] for r in visible}
    # The raw baseline can use a first-person, unclassified source. It cannot promote quotations or advice.
    cards = {}
    for sid,title,turns in sources:
        ref = call(root,project,"source",source_id=sid)["messages"][0]
        if ref["origin"] == "pasted":
            continue
        entry = next((r for r in visible if r["message_id"] == ref["id"]),None)
        if ref["speaker"] == "assistant" and (not entry or entry["attribution"] != "adopted_assistant"):
            continue
        cards[sid] = {"id":sid, "date":ref["occurred_at"][:16], "topic":title, "text":ref["text"],
                      "author":entry["attribution"] if entry else "archived_user_turn",
                      "version":entry["version"] if entry else 1}
    # Check default scope and explicitly attributed retrieval, independent of link recommendations.
    ownership = {}
    for title,query in (("advice","AI给训练数据公开提过什么建议？"),("adopt","审稿 作者姓名"),
                        ("applied","我独立完成了离线副本的还原"),("quote","作者 项目统一模板")):
        found = call(root,project,"recall",query=query,mode="pull",limit=2)["items"]
        ownership[title] = [[r["source_id"],r["attribution"],r["kind"]] for r in found]
    assert not ({"s13","s23"} & set(cards))
    results, packets = {}, {}
    for query in incoming:
        qid, title, body = query
        alt = folder / qid
        shutil.copytree(root,alt)
        timed(times,"capture_one",ingest,alt,project,[source(query,500)])
        updated = call(alt,project,"overview")
        relevant = {r["id"]:r["source_id"] for r in active(updated)}
        prospects = call(alt,project,"candidates")["relations"]
        local = set()
        for pair in prospects:
            src = {relevant.get(pair[k]) for k in ("left_id","right_id")}
            if qid in src:
                local.update(src-{qid,None})
        assert len(local) <= 2
        hits = timed(times,"pull",call,root,project,"recall",mode="pull",query=body,limit=2)["items"]
        current = [r["source_id"] for r in hits]
        raw = timed(times,"raw",retrieve,query,cards)
        topic = timed(times,"topic",retrieve,query,cards,True)
        expanded = timed(times,"keys",retrieve,query,cards,True,tags)
        flat = timed(times,"flat_keys",retrieve,query,cards,False,tags)
        lex = [r["id"] for r in rank(plain(body),list(cards.values()))[:2]]
        pools = dict(auto=sorted(local),current=current,lexical=lex,raw=raw,topic=topic,
                     flat_keys=flat,keys=expanded,views=expanded)
        payload = {}
        for method,group in pools.items():
            if method == "current":
                excerpts = [note(dict(id=r["source_id"],date=r["occurred_at"][:16],
                                 topic=r["topic"],author=r["attribution"],version=r["version"],text=r["text"]))
                            for r in hits]
            else:
                excerpts = [note(cards[k],tags[k] if method in ("keys","views","flat_keys") else None,
                                 method == "views") for k in group]
            assert len(excerpts) <= 2 and all(len(compact(x)) <= 450 for x in excerpts)
            payload[method] = excerpts
        # One weak gate on each method; do not interpret this as semantic validation.
        weak = {m:next((k for k in pool if k in cards and
                        len(tokens(plain(cards[k]["text"])) & tokens(plain(body))) >= 3),"")
                for m,pool in pools.items()}
        results[qid] = {"pool":pools,"weak":weak}
        packets[qid] = payload
    # Same sources without titles, just like a newly captured hook session.
    blank, bp, _ = project_at(folder / "blank")
    ingest(blank,bp,[source(r,i*10,False) for i,r in enumerate(archive+incoming)])
    return {"visible":sorted(set(ids.values())),"cards":cards,"ownership":ownership,"cases":results,
            "untitled_candidates":len(call(blank,bp,"candidates")["relations"]),
            "untitled_topics":[t["topic"] for t in call(blank,bp,"overview")["topics"]]}, packets
