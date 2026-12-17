"""Offline retrieval-only replay. Run from the repository root with -I -B.

No automatic weight download, account access or writes outside the new result file
and a temporary synthetic project. The E5 arm requires --e5 DIRECTORY.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "northstar-next"
sys.path.insert(0, str(OLD))
import lab
import links
from northstar_agent_memory import comparison as c

E5 = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "model_int8.onnx": "4d24e2bc01a447951524466ef533e52944bf48509e6552810bcee1a2711cb02c",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class Encoder:
    def __init__(self, folder):
        start = perf_counter()
        import numpy
        import onnxruntime as ort
        import tokenizers
        sizes = {}
        for name, expected in E5.items():
            path = folder / name
            with path.open("rb") as fp:
                if hashlib.file_digest(fp, "sha256").hexdigest() != expected:
                    raise ValueError("E5 checksum mismatch: " + name)
            sizes[name] = path.stat().st_size
        self.np = numpy
        self.tok = tokenizers.Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tok.enable_padding(pad_id=self.tok.token_to_id("<pad>"), pad_token="<pad>")
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        self.model = ort.InferenceSession(str(folder / "model_int8.onnx"), sess_options=opt,
                                          providers=["CPUExecutionProvider"])
        self.info = dict(onnxruntime=ort.__version__, tokenizers=tokenizers.__version__,
                         numpy=numpy.__version__, sizes=sizes, sha256=E5, provider=self.model.get_providers(),
                         load_ms=round(1000 * (perf_counter() - start), 3), inferences=0, texts=0)

    def encode(self, prefix, texts):
        np = self.np
        output = []
        for start in range(0, len(texts), 16):
            batch = self.tok.encode_batch([prefix + t for t in texts[start:start + 16]])
            assert all(len(x.ids) <= 512 for x in batch)
            ids = np.asarray([x.ids for x in batch], dtype=np.int64)
            mask = np.asarray([x.attention_mask for x in batch], dtype=np.int64)
            vectors, = self.model.run(["last_hidden_state"], {
                "input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})
            pooled = (vectors * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            output.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
            self.info["inferences"] += 1
            self.info["texts"] += len(batch)
        return np.vstack(output)


def rank_archive(query, rows):
    # Follow the original experiment, including its leading format removal.
    by_id = {r["source_id"]: r for r in rows}
    scores = links.bm25(links.plain(query), {k: " " + links.plain(r["text"]) for k, r in by_id.items()})
    return c._distinct([(score, by_id[k]) for k, score in scores.items() if score > 0], 16)


def grouped(cases, methods):
    groups = defaultdict(list)
    for case in cases:
        groups[case["group"]].append(case)
        if case["group"].endswith(("_ab", "_ba")):
            groups[case["group"][:-3] + "_both_directions"].append(case)
    result = {}
    for group, rows in groups.items():
        result[group] = {}
        for method in methods:
            metrics = result[group][method] = {}
            for k in (2, 8, 16):
                picks = [r["ranks"][method][:k] for r in rows]
                hits = [len(set(rs) & set(r["expected"])) for rs, r in zip(picks, rows)]
                metrics[str(k)] = dict(n=len(rows), nonempty=sum(map(bool, picks)),
                                       returned=sum(map(len, picks)), off_target=sum(map(len, picks)) - sum(hits),
                                       any=sum(map(bool, hits)), all=sum(bool(v) and v == len(r["expected"])
                                                                      for v, r in zip(hits, rows)))
    return result


def evaluate(folder, sources, probes, model):
    times = defaultdict(list)
    root, project, _ = lab.project_at(folder)
    lab.timed(times, "ingest", lab.ingest, root, project, sources)
    pool = lab.timed(times, "pool", c.evidence_pool, root, project, {}, "owner")
    cards = {r["source_id"]: r for r in sorted(pool, key=lambda r: r["source_id"])}
    assert len(pool) == len(cards) == (16 if len(sources) == 16 else 46)
    assert not set(cards).intersection({"s13", "s23"})
    for key, row in cards.items():
        msg, = lab.call(root, project, "source", source_id=key, message_id=row["message_id"])["messages"]
        assert msg["speaker"] == row["speaker"] and msg["text"] == row["text"] and row["basis"] == "message"
        assert msg["text"][row["start"]:row["end"]] == row["text"]
        assert row["attribution"] == {"s20": "adopted_assistant", "s22": "archived_user_turn"}.get(key, "user_stated")
    methods = ["archive_bm25", "full_bm25", "old_raw", "old_fusion"]
    if model:
        methods.append("e5")
        matrix = lab.timed(times, "e5.prepare", model.encode, "passage: ", [r["text"] for r in cards.values()])
        indices = {key: i for i, key in enumerate(cards)}
    cases = []
    for name, group, question, anchor, expected in probes:
        query = cards[anchor]["text"] if anchor else question
        rows = [r for r in cards.values() if c._fingerprint(r["text"]) != c._fingerprint(query)
                and (not anchor or r["message_id"] != cards[anchor]["message_id"])]
        ranks = {}
        def semantic():
            vector, = model.encode("query: ", [query])
            scores = matrix[[indices[r["source_id"]] for r in rows]] @ vector
            return c._distinct(list(zip(scores.tolist(), rows)), 16)
        for method in methods:
            if method in {"old_raw", "old_fusion"}:
                expand = method == "old_fusion"
                data = lab.timed(times, method + ".prepare", c.prepare, rows, expand=expand)
                result = lab.timed(times, method, c.rank_candidates, query, data,
                                   expand=expand, fusion=expand, limit=16)
                assert c.rank_candidates(query, data, expand=expand, fusion=expand) == result[:2]
            elif method == "e5":
                result = lab.timed(times, method, semantic)
            else:
                result = lab.timed(times, method, rank_archive if method == "archive_bm25" else c.rank_raw, query, rows)
            ranks[method] = [r["source_id"] for r in result]
        docs = {r["source_id"]: dict(topic="", text=r["text"]) for r in rows}
        historical = links.retrieve(["", "", query], docs)
        if ranks["archive_bm25"][:2] != historical:
            assert len(historical) == 2 and historical[:1] == ranks["archive_bm25"][:1]
            assert len({c._fingerprint(cards[k]["text"]) for k in historical}) == 1
        cases.append(dict(name=name, group=group, query=query, anchor=anchor, expected=expected,
                          eligible=len(rows), historical_two=historical, ranks=ranks))
    timing = {name: dict(n=len(values), median=round(median(values), 3), total=round(sum(values), 3))
              for name, values in times.items()}
    return dict(records={k: {f: r[f] for f in ("text", "speaker", "attribution", "version")}
                         for k, r in cards.items()}, cases=cases, summary=grouped(cases, methods), ms=timing)


def examples(name, group, pair, query):
    a, b = pair
    yield (name, group, query, None, pair)
    yield (name + "a", group + "_ab", "", a, [b])
    yield (name + "b", group + "_ba", "", b, [a])


def replay(folder, model):
    audit = HERE / "audit/s2-audit-cases.json"
    assert digest(audit) == "fc9aa90c0bf712938b4028fcdaab474a0e69cfe2e740831f9993c8bc73de436d"
    data = read(audit)
    sources = []
    probes = []
    for arm in (0, 1):
        for i, case in enumerate(data["pairs"]):
            sid = f"rec{((i + arm * 8) * 11 + 5) % 29:02d}"
            title, text = case[2 + 2 * arm:4 + 2 * arm]
            sources.append((sid, title, [(7 * len(sources), "user", text)]))
    for i, case in enumerate(data["pairs"]):
        probes.extend(examples(case[0], "cross" if i < 6 else "literal",
                               [sources[i][0], sources[i + 8][0]], case[6]))
    probes.extend((name, "negative", query, None, []) for name, query in data["neg"])
    audit_run = evaluate(folder / "audit", sources, probes, model)
    prior = read(HERE / "audit/s2-knowledge.json")["results"]
    assert all(row["ranks"]["old_fusion"][:2] == prior[row["name"]]["candidates"] for row in audit_run["cases"])
    old = read(OLD / "archive.json") + read(OLD / "incoming.json")
    sources = [links.source(row, (i if i < 28 else i + 22) * 10) for i, row in enumerate(old)]
    probes = []
    for name, pair, query in runpy.run_path(str(HERE.parent / "northstar-stage2/review/northstar-review-probe.py"))["pairs"]:
        if name == "p0":
            probes.append((name, "control", query, None, pair))
        else:
            probes.extend(examples(name, "third", pair, query))
    previous = evaluate(folder / "previous", sources, probes, model)
    root, project, _ = lab.project_at(folder / "no-prefix")
    lab.ingest(root, project, [(sid, "", [(i, "user", body[3:])])
                               for i, (sid, _, body) in enumerate([old[0], old[28]])])
    bare = c.evidence_pool(root, project, {}, "owner")
    assert not c._snapshot(root, project, {}, "owner")
    assert len(bare) == 2 and all(r["attribution"] == "archived_user_turn" and r["stance"] == "unconfirmed"
                                  and not r.get("practice") for r in bare)
    return dict(audit=audit_run, previous=previous,
                no_prefix=[{k: r[k] for k in ("text", "speaker", "attribution", "stance", "kind")} for r in bare])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--e5", type=Path)
    args = parser.parse_args()
    if not __debug__ or args.out.exists():
        parser.error("use assertions and a fresh result path")
    encoder = Encoder(args.e5) if args.e5 else None
    with lab.temporary() as folder:
        report = replay(folder, encoder)
    report.update(python=sys.version, model=encoder.info if encoder else None, provider_calls=0,
                  comparison_sha256_lf=digest(Path(c.__file__)), replay_sha256_lf=digest(Path(__file__)))
    lab.write(args.out, report)
    for corpus in ("audit", "previous"):
        for group, values in report[corpus]["summary"].items():
            if not group.endswith(("_ab", "_ba")):
                print(group, {key: [pair["all"] for pair in row.values()] for key, row in values.items()})
