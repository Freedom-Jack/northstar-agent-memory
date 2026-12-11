"""Bind, then calibrate a local Qwen judge on prewritten development probes. No test split is read."""
import argparse
from collections import Counter
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from zipfile import ZipFile


WHEEL = "ec59a2c40c64200e53407b383594b665734a1db05d3e61ca0d049ab68535fed3"
GGUF = "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"
RUNTIME = "71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd"
MODEL = "Qwen3-4B-Q4_K_M"
SEED = 20261028
CONTEXT = 8192
BATCH = 8
PROBES = "fb5a75b2007f68fdd54ef1035147d479e64ae9739af4506ce737a8e58424a07e"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_new(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect from private loopback service refused")


def gpu_memory():
    process = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, timeout=10, text=True)
    return int(process.stdout.strip()) if not process.returncode else None


def peak_rss(process):
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32), ("peak", ctypes.c_size_t),
                    ("other", ctypes.c_size_t * 7)]
    record = Counters()
    record.cb = ctypes.sizeof(record)
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(process._handle)), ctypes.byref(record), record.cb)
    return record.peak if ok else None


class LoopbackPort:
    def __init__(self, folder, authorization, port, binding):
        self.base = f"http://127.0.0.1:{port}"
        self.headers = {"Authorization": "Bearer " + authorization, "Content-Type": "application/json"}
        self.client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.ledger = folder / "calls.jsonl"
        self.binding = binding
        self.cache = {}
        self.replayed = 0
        self.new = 0
        if self.ledger.exists():
            for line in self.ledger.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row["binding"] != binding or row["key"] in self.cache:
                    raise ValueError("resume ledger binding or uniqueness check failed")
                self.cache[row["key"]] = row

    def api(self, path, payload=None):
        encoded = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(self.base + path, data=encoded, headers=self.headers)
        with self.client.open(request, timeout=180) as reply:
            return json.load(reply)

    def complete(self, req):
        from northstar_agent_memory.models.port import ModelResult, Usage
        if req.family != "qwen" or req.purpose not in ("judge.qa", "judge.qa.batch"):
            raise ValueError("port accepts only this development judge")
        payload = {"model": MODEL, "messages": [{"role": "system", "content": req.system}, *req.messages],
                   "temperature": 0, "seed": SEED, "max_tokens": req.max_tokens,
                   "chat_template_kwargs": {"enable_thinking": False},
                   "response_format": {"type": "json_schema", "json_schema": {"name": "grade", "strict": True, "schema": req.schema}}}
        key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        if key in self.cache:
            row = self.cache[key]
            self.replayed += 1
        else:
            start = time.monotonic()
            reply = self.api("/v1/chat/completions", payload)
            choice = reply["choices"][0]
            if choice["finish_reason"] != "stop" or reply["model"] != MODEL:
                raise RuntimeError("judge failed to finish or served unexpected model")
            parsed = json.loads(choice["message"]["content"])
            # Only labels, local pairing IDs, checksums and usage survive. Remove model reasoning and wording.
            for verdict in parsed.get("verdicts", [parsed]):
                verdict["rationale"] = ""
            row = {"key": key, "binding": self.binding, "parsed": parsed, "usage": reply["usage"],
                   "seconds": round(time.monotonic() - start, 3)}
            with self.ledger.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            self.cache[key] = row
            self.new += 1
            print(f"Local judge completed {len(self.cache)} model requests", flush=True)
        u = row["usage"]
        return ModelResult(text="", parsed=row["parsed"], usage=Usage(input_tokens=u["prompt_tokens"], output_tokens=u["completion_tokens"]),
                           cost_usd=0.0, latency_s=row["seconds"], family="qwen", model=MODEL, served_model=MODEL, stop_reason="stop")


def run(args):
    root = args.assets.resolve()
    weights = root / "Qwen3-4B-Q4_K_M.gguf"
    archive = root / "llama-b13171-bin-win-vulkan-x64.zip"
    binary = root / "runtime/llama-server.exe"
    if (sha(args.wheel), sha(archive), sha(weights), sha(args.probes)) != (WHEEL, RUNTIME, GGUF, PROBES):
        raise RuntimeError("official assets or shipping wheel digest differs")
    with ZipFile(archive) as z:
        native_files = [n for n in z.namelist() if n.lower().endswith((".dll", ".exe"))]
        if not native_files or not all((root / "runtime" / n).read_bytes() == z.read(n) for n in native_files):
            raise RuntimeError("unpacked runtime differs from signed-in-source release digest")
    with tempfile.TemporaryDirectory(prefix="ns-calibration-") as temp:
        folder = Path(temp).resolve()
        with ZipFile(args.wheel) as z:
            z.extractall(folder / "wheel")
        sys.path.insert(0, str(folder / "wheel"))
        os.environ["NORTHSTAR_HOME"] = str(folder / "isolated")
        from northstar_agent_memory.eval import judge as jd
        from northstar_agent_memory.eval.types import QAItem
        dev = json.loads(args.dev_manifest.read_text(encoding="utf-8"))["items_frozen"]
        raw = [json.loads(line) for line in args.probes.read_text(encoding="utf-8").splitlines()]
        if len(set(dev)) != 50 or {r["item_id"] for r in raw} != set(dev):
            raise ValueError("development subset mismatch")
        keys = {(r["item_id"], r["kind"]) for r in raw}
        if len(keys) != len(raw) or any(not r["answer"].strip() or r["family"] != "openai" for r in raw):
            raise ValueError("invalid probe identity or author provenance")
        if {r["item_id"] for r in raw if r["kind"] == "positive"} != set(dev):
            raise ValueError("development positives missing")
        if {r["kind"] for r in raw} != {"positive", *jd.NEGATIVE_KINDS}:
            raise ValueError("not all applicable wrong-answer modes are represented")
        items, probes = {}, []
        for r in raw:
            item = QAItem(r["item_id"], "longmemeval_s", r["question"], r["gold_answer"], r["question_type"], [],
                          abstention=r["abstention"], split="dev")
            if item.id in items and items[item.id] != item:
                raise ValueError("reference changed across probes")
            items[item.id] = item
            probes.append(jd.ProbeAnswer(item.id, r["kind"], r["answer"], r["family"]))
        counts = Counter(p.kind for p in probes)
        cmd = [str(binary), "--offline", "--host", "127.0.0.1", "--no-webui", "--alias", MODEL,
               "--model", str(weights), "--ctx-size", str(CONTEXT), "--parallel", "1", "--threads", "6",
               "--device", "Vulkan1", "--n-gpu-layers", "99", "--seed", str(SEED), "--reasoning-budget", "0"]
        spec = {"wheel_sha256": WHEEL, "weights_sha256": GGUF, "weights_bytes": weights.stat().st_size, "runtime_zip_sha256": RUNTIME,
                "runtime_zip_bytes": archive.stat().st_size, "verified_native_files": len(native_files), "server_sha256": sha(binary),
                "driver_sha256": sha(Path(__file__)), "development_id_manifest_sha256": sha(args.dev_manifest),
                "probe_sha256": sha(args.probes), "probe_count": len(raw), "counts": dict(counts),
                "judge_model": MODEL, "judge_family": "qwen", "probe_author_family": "openai", "batch_size": BATCH, "seed": SEED,
                "release_prompt_hash": jd.prompt_hash(BATCH), "temperature": 0, "thinking_enabled": False, "context_tokens": CONTEXT,
                "backend": "Vulkan1, NVIDIA GeForce RTX 2060 (6 GiB); CPU 6 threads", "concurrency": 1,
                "case_scope": "existing public 50-ID development set only; newly authored challenge labels",
                "minimum_wrong_probes": jd.MIN_WRONG_PROBES, "false_accept_rate_exclusive_ceiling": 0.10,
                "minimum_true_accept_rate": jd.MIN_TRUE_ACCEPT, "invalid_or_incomplete": "no pass",
                "published_model_source": "https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b",
                "published_runtime_source": "https://github.com/ggml-org/llama.cpp/releases/tag/b13171"}
        if args.stage == "freeze":
            write_new(args.freeze, {**spec, "frozen_utc": datetime.now(timezone.utc).isoformat()})
            return
        saved = json.loads(args.freeze.read_text(encoding="utf-8"))
        if any(saved[k] != v for k, v in spec.items()) or args.result.exists():
            raise RuntimeError("freeze differs, or a final result already exists")
        args.cache.mkdir(parents=True, exist_ok=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        keyfile = folder / "key"
        key = secrets.token_urlsafe(32)
        keyfile.write_text(key + "\n", encoding="ascii")
        transport = LoopbackPort(args.cache, key, port, sha(args.freeze))
        model_env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "PATH") if k in os.environ}
        model_env.update(HF_HUB_OFFLINE="1", LLAMA_ARG_OFFLINE="1")
        start = time.monotonic()
        baseline_gpu = gpu_memory()
        logfile = args.cache / "server.log"
        with logfile.open("wb") as log:
            process = subprocess.Popen([*cmd, "--port", str(port), "--api-key-file", str(keyfile)], env=model_env, cwd=folder,
                                       stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                for _ in range(240):
                    if process.poll() is not None:
                        raise RuntimeError(f"local inference service exited {process.returncode} before readiness")
                    try:
                        if transport.api("/health").get("status") == "ok":
                            break
                    except (TimeoutError, OSError):
                        pass
                    time.sleep(0.5)
                else:
                    raise TimeoutError("native model load did not complete")
                if MODEL not in {r["id"] for r in transport.api("/v1/models")["data"]}:
                    raise RuntimeError("unexpected bound service model")
                ready = time.monotonic() - start
                loaded_gpu = gpu_memory()
                calibrated = jd.meta_evaluate(jd.QAJudge(transport, "qwen", batch_size=BATCH), items.values(), probes, seed=SEED)
                memory = peak_rss(process)
                final_gpu = gpu_memory()
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=20)
        verdict = jd.verdict(calibrated, 0.10)
        elapsed = time.monotonic() - start
        rows = list(transport.cache.values())
        receipt = {"protocol_sha256": sha(args.freeze), "private_request_ledger_sha256": sha(transport.ledger),
                   "model": MODEL, "family": "qwen", "served_model": calibrated.judge_model,
                   "model_load_seconds": round(ready, 3), "wall_seconds_this_run": round(elapsed, 3),
                   "model_call_seconds": round(sum(r["seconds"] for r in rows), 3), "local_requests": len(rows),
                   "new_requests_this_run": transport.new, "cached_requests_this_run": transport.replayed,
                   "input_tokens": sum(r["usage"]["prompt_tokens"] for r in rows), "output_tokens": sum(r["usage"]["completion_tokens"] for r in rows),
                   "platform": platform.platform(), "process_peak_working_set_bytes": memory,
                   "temporary_assets_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()), "gpu_mib_whole_device": {
                       "before_load": baseline_gpu, "after_load": loaded_gpu, "end_of_grading": final_gpu},
                   "offline": True, "external_inference_calls": 0, "metered_cost_usd": 0, "final_test_answers_read": 0,
                   "release_calibration_verdict": verdict, "n_positive": calibrated.n_positives, "n_negative": calibrated.n_negatives,
                   "false_accept_count": len(calibrated.false_accepts), "false_accept_rate": calibrated.false_accept_rate,
                   "false_accept_wilson_upper95": calibrated.false_accept_upper95, "true_accept_rate": calibrated.true_accept_rate,
                   "negatives_by_kind": calibrated.n_by_kind, "false_accept_rates_by_kind": calibrated.false_accept_by_kind,
                   "calibration_limit": "reference-grounded independently authored development probes; no human validation and no final semantic QA run"}
        write_new(args.result, receipt)
        print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "measure"))
    for arg in ("assets", "wheel", "dev_manifest", "probes", "freeze", "cache", "result"):
        parser.add_argument(arg, type=Path)
    run(parser.parse_args())
