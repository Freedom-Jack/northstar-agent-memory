"""Pinned llama.cpp process for isolated, synthetic trials. No provider credentials."""
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time

MODEL = "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"
REVISED = "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
BINARY = "71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd"


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


@contextmanager
def run(directory, record, limit, *, revised=False):
    directory = Path(directory).resolve()
    model = directory / ('Qwen3.5-4B-Q4_K_M.gguf' if revised else 'Qwen3-4B-Q4_K_M.gguf')
    weights = REVISED if revised else MODEL
    if sha(model) != weights or sha(directory/'vulkan.zip') != BINARY:
        raise ValueError('unexpected Vulkan build or weights')
    from zipfile import ZipFile
    import tempfile
    with tempfile.TemporaryDirectory(prefix="ns-local-") as tmp:
        with ZipFile(directory/'vulkan.zip') as z:
            z.extractall(tmp)
        exe, = Path(tmp).rglob('llama-server.exe')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        key = secrets.token_hex(32)
        env = {k:v for k,v in os.environ.items() if k.upper() in ('TEMP','TMP','SYSTEMROOT','WINDIR','NUMBER_OF_PROCESSORS')}
        cmd = [exe,'--model',model,'--offline','--host','127.0.0.1','--port',str(port),
               '--api-key',key,'--no-webui','--no-ui-mcp-proxy','--reasoning','off',
               '-c','6144','-np','1','-ngl','all','-t','4','--log-disable']
        start = time.monotonic()
        proc = subprocess.Popen(cmd,env=env,cwd=exe.parent,stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        lock = threading.Lock()
        count = 0

        def post(request):
            conn = HTTPConnection('127.0.0.1',port,timeout=120)
            try:
                conn.request('POST','/v1/chat/completions',json.dumps(request).encode(),
                             {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
                response = conn.getresponse()
                data = json.loads(response.read())
                if response.status != 200:
                    raise ValueError(data.get('error',{}).get('message','local model unavailable'))
                return data
            finally:
                conn.close()

        def infer(request):
            nonlocal count
            with lock:
                if count >= limit:
                    raise ValueError('local trial budget exhausted')
                count += 1
                digest = hashlib.sha256(json.dumps(request,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                start = time.monotonic()
                log = dict(request=request,digest=digest,weights=weights,build=BINARY)
                try:
                    raw = post(request)
                    choice = raw['choices'][0]
                    log.update(output=choice['message']['content'],stop=choice['finish_reason'],
                               usage=raw['usage'],timings=raw.get('timings'))
                    if choice['finish_reason'] == 'stop':
                        return json.loads(log['output'])
                except (ValueError, KeyError, OSError) as exc:
                    log.update(error=str(exc)[:240])
                finally:
                    record(dict(log,seconds=round(time.monotonic()-start,3)))
                return None
        try:
            while True:
                if proc.poll() is not None or time.monotonic()-start>100:
                    raise RuntimeError('model initialization failed')
                conn = HTTPConnection('127.0.0.1',port,timeout=2)
                try:
                    conn.request("GET","/health",headers={'Authorization':'Bearer '+key})
                    if conn.getresponse().status == 200:
                        break
                except OSError:
                    pass
                finally:
                    conn.close()
                time.sleep(.2)
            print('ready',round(time.monotonic()-start,2),flush=True)
            yield infer
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)
