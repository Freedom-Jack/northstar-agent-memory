"""Loopback-only desktop reader. Text from records is always inserted as text, never markup."""
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler
from importlib.resources import files
import secrets
import sys
import threading
import time
import webbrowser

from . import product
from .loopback import LoopbackHTTPServer
from .runtime_cli import decide


def make_server(root, project, session, *, bootstrap_ticket=None):
    token = secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self,code,content,kind):
            self.send_response(code)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(content)

        def local(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            assets = {"/":("reader.html","text/html"),"/reader.css":("reader.css","text/css"),"/reader.js":("reader.js","text/javascript")}
            if not self.local() or self.path not in assets:
                return self.send(404,b"","text/plain")
            asset,kind = assets[self.path]
            self.send(200,files(__package__).joinpath("ui",asset).read_bytes(),kind+"; charset=utf-8")

        def do_POST(self):
            if self.local() and self.path=="/launch" and bootstrap_ticket is not None:
                raw_length = self.headers.get("Content-Length","")
                if not raw_length.isdecimal() or len(raw_length)>3 or int(raw_length)>100:
                    return self.send(403,b"{}","application/json")
                submitted = self.rfile.read(int(raw_length))
                with self.server.ticket_lock:
                    if self.server.ticket is None or not hmac.compare_digest(submitted,b"ticket="+self.server.ticket):
                        return self.send(403,b"{}","application/json")
                    self.server.ticket=None
                self.send_response(303)
                self.send_header("Location","/#"+token)
                self.send_header("Cache-Control","no-store")
                self.send_header("Referrer-Policy","no-referrer")
                self.send_header("Content-Length","0")
                self.end_headers()
                return
            if not self.local() or self.path!="/api" or not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+token):
                return self.send(403,b"{}","application/json")
            origin = self.headers.get("Origin")
            if origin and origin != "http://"+self.headers["Host"]:
                return self.send(403,b"{}","application/json")
            try:
                size = int(self.headers.get("Content-Length",0))
                if not 0<size<=64000:
                    raise ValueError("invalid request size")
                body = json.loads(self.rfile.read(size))
                name,args = body["name"],body.get("args",{})
                self.server.last_activity=time.monotonic()
                if name=="keepalive":
                    result={"status":"ok"}
                elif name=="decide":
                    if args.get("as_of"):
                        raise ValueError("historical views are read-only")
                    result = decide(root,project,session,args["relation_id"],args["confirm"] is True)
                else:
                    result = product.tool_call(root,project,name,args,session=session)
                self.send(200,json.dumps(result,ensure_ascii=False).encode(),"application/json")
            except (ValueError,KeyError,TypeError,OSError,RuntimeError) as err:
                self.send(400,json.dumps({"error":str(err)}).encode(),"application/json")

    server = LoopbackHTTPServer(0, Handler)
    server.ticket_lock=threading.Lock()
    server.ticket=bootstrap_ticket.encode("ascii") if bootstrap_ticket else None
    server.last_activity=time.monotonic()
    return server,f"http://127.0.0.1:{server.server_port}/#{token}"


def serve(root,project,session,*,open_browser=True):
    server,url = make_server(root,project,session)
    with server:
        print(url,flush=True)
        if open_browser and has_display():
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def has_display():
    return not sys.platform.startswith("linux") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
