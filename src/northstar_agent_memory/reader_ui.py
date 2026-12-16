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

from . import product, read_access
from .core import reader_handles
from .loopback import LoopbackHTTPServer
from .runtime_cli import decide


_READER_QUERIES={"overview","workspace","recall","source","edition_source","relations","compare"}


def _landing(root,project,session):
    """One initial render, one set of request-local handles, two checked views."""
    from . import policy
    prior=policy.delivery_token(root,project,session)
    overview=product.tool_call(root,project,"overview",{},session=session)
    if overview.get("status") or not overview.get("workspace_home"):
        return overview
    home=product.tool_call(root,project,"workspace",{"_review":True},session=session)
    if home.get("status") in {"read_off","selection_changed","maintenance_pending"}:
        return {"status":home["status"],"items":[]}
    if prior!=policy.delivery_token(root,project,session):
        return {"status":"selection_changed","items":[]}
    return dict(overview,landing=home)


def _edition_source(root,project,session,args):
    """Resolve a visible edition and its original together, without exporting the map."""
    from . import decision_read, policy
    stale={"status":"selection_changed","items":[]}
    required={"id","version","latest","message_id","source_id"}
    if (not isinstance(args,dict) or set(args)-{"as_of"}!=required
            or not all(isinstance(args[key],str) and args[key] for key in ("id","source_id","message_id"))
            or not all(type(args[key]) is int and args[key]>0 for key in ("version","latest"))):
        raise ValueError("请从当前版本重新打开原话。")
    prior=policy.delivery_token(root,project,session)
    cutoff=args.get("as_of")
    if decision_read.pending(root,[project],project,session,cutoff):
        return {"status":"maintenance_pending","items":[]}
    # Resolve with the full authorized set. Restricting the query to one
    # source could hide a later withdrawal recorded in a different one.
    rows=product._records(root,[project],{"as_of":cutoff},project,session,history=True)
    editions=[r for r in rows if r["id"]==args["id"] and r["source_id"]==args["source_id"]
              and r["message_id"]==args["message_id"] and r["kind"] not in product._UNADOPTED
              and r.get("attribution")!="not_adopted"]
    match=[r for r in editions if r["version"]==args["version"]]
    if len(match)!=1 or max(r["version"] for r in editions)!=args["latest"]:
        return stale
    source=product.tool_call(root,project,"source",dict(source_id=args["source_id"],
                             message_id=args["message_id"],as_of=cutoff),session=session)
    if (len(source.get("messages",[]))!=1 or source.get("source_id")!=args["source_id"] or
            source["messages"][0]["id"]!=args["message_id"]):
        return stale
    edition=match[0]
    # Opening the original proposal or the exact later withdrawal should
    # tell the same story. Use only the already authorized, dated records.
    # The client cannot supply a second source or choose a change by text.
    head=max(editions,key=lambda r:r["version"])
    if head.get("action") in {"natural_withdraw","supersede"} and edition["version"]>=head["version"]-1:
        from .prior_choice import links_change
        previous=[r for r in editions if r["version"]==head["version"]-1 and r.get("action")=="adopt"]
        if len(previous)==1:
            changes=[r for r in rows if links_change(previous[0],head,r)]
            if len(changes)==1:
                edition=previous[0]
                change=changes[0]
                quote={k:change[k] for k in ("id","version","source_id","message_id","speaker",
                                              "occurred_at","start","end","text")}
                source=dict(source,adoption={k:edition[k] for k in ("id","version","source_id","message_id",
                            "change_evidence","start","end","text","attribution","action")},
                            disposition=dict(quote,status=head["status"]))
    if (edition.get("attribution")=="adopted_assistant" and edition.get("action")=="adopt"
            and edition.get("change_evidence")):
        message=source["messages"][0]
        ref=edition.get("change_evidence") or {}
        if (message["speaker"]!="assistant" or ref.get("source_id")!=args["source_id"]
                or not ref.get("message_id") or message["text"][edition["start"]:edition["end"]]!=edition["text"]):
            return stale
        reply=product.tool_call(root,project,"source",dict(source_id=ref["source_id"],
                                message_id=ref["message_id"],as_of=cutoff),session=session)
        if (len(reply.get("messages",[]))!=1 or reply.get("source_id")!=ref["source_id"]
                or reply["messages"][0]["id"]!=ref["message_id"] or reply["messages"][0]["speaker"]!="user"):
            return stale
        source=dict(source,confirmation=reply["messages"][0])
    if prior!=policy.delivery_token(root,project,session):
        return stale
    return dict(source,edition=product._public_row(match[0],cutoff))


def _direction_evidence(root, project, session, source, ref):
    """Resolve one current conversation span. Unadopted feedback isn't a map fact."""
    from . import policy, sessions
    unavailable = "依据已更改或不可用，请重新检查这段会话。"
    if (not isinstance(ref,dict) or ref.get("source_id") != source
            or not isinstance(source,str) or not sessions.enabled()
            or any(type(ref.get(k)) is not int for k in ("version","start","end"))):
        raise ValueError(unavailable)
    before = policy.delivery_token(root,project,session)
    _, messages, _, _, omitted = sessions._snapshot(root,project,session,source)
    for row in [*messages,*(r for r in omitted.values() if r)]:
        if (row["id"] != ref.get("message_id") or row["version"] != ref["version"]
                or any(row.get(k)!=ref.get(k) for k in ("speaker","turn_id","origin","item_id"))):
            continue
        start = ref["start"] - row.get("start",0)
        end = ref["end"] - row.get("start",0)
        if (0 <= start < end <= len(row["text"]) and sessions.enabled()
                and policy.enabled(root,project,"read",session)
                and before == policy.delivery_token(root,project,session)):
            result = {"text":row["text"][start:end]}
            if row["version"] > 1:
                edition = next((r for r in product._records(root,[project],{},project,session,history=row["id"] in omitted)
                                if r["id"]==row.get("item_id") and r["version"]==row["version"]), None)
                if not edition or before != policy.delivery_token(root,project,session):
                    raise ValueError(unavailable)
                result["attribution"] = edition["attribution"]
            return result
    raise ValueError(unavailable)


def make_server(root, project, session, *, bootstrap_ticket=None):
    token = secrets.token_urlsafe(32)
    # A reader can answer only an offer issued on this live page's server.
    # Closing the server clears the page grant even if pagehide never runs.
    permits = {}
    lock = threading.Lock()
    class ReaderServer(LoopbackHTTPServer):
        def server_close(self):
            from . import sessions
            super().server_close()
            with lock:
                closing = list(permits.items())
                permits.clear()
            for source,offer in closing:
                sessions.cancel_offer(root,project,session,source,offer)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self,code,content,kind):
            try:
                self._send(code,content,kind)
            except (ConnectionError,TimeoutError):
                # Closing the tab during a review must not retry a response or
                # perform another write to an already disconnected socket.
                return

        def _send(self,code,content,kind):
            self.send_response(code)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store")
            if getattr(self,"read_revision",None):
                self.send_header("X-Read-Revision",self.read_revision)
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(content)

        def local(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            assets = {"/":("reader.html","text/html"),"/reader.css":("reader.css","text/css"),"/reader.js":("reader.js","text/javascript")}
            assets["/workspace.js"]=("workspace.js","text/javascript")
            assets["/progress.js"]=("progress.js","text/javascript")
            assets["/trace.js"]=("trace.js","text/javascript")
            assets["/read_access.js"]=("read_access.js","text/javascript")
            if self.path=="/?progress=1":
                assets[self.path]=assets["/"]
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
                protected = name not in {"keepalive","read_status","read_control","progress_cancel"}
                if protected and name not in _READER_QUERIES:
                    self.read_revision = read_access.permitted_revision(root,project,session)
                    if not self.read_revision:
                        return self.send(200,b'{"items":[],"status":"read_off"}',"application/json")
                if name=="read_status":
                    result=read_access.status(root,project,session,local=True)
                elif name=="read_control":
                    if not isinstance(args,dict) or args.keys()-{"target","action","expected_revision","checkpoint"}:
                        raise ValueError("无效的读取操作。")
                    result=read_access.control(root,project,session,**args)
                elif name in {"preference_list","preference_correct"}:
                    from . import history_use
                    if not isinstance(args,dict) or args.get("as_of"):
                        raise ValueError("请回到当前日期核对历史偏好。")
                    if name=="preference_list":
                        if args.keys()-{"text"} or not isinstance(args.get("text",""),str):
                            raise ValueError("无效的问题。")
                        result=history_use.preferences(root,project,session,**args)
                    else:
                        if set(args)!={"id","action","expected_revision"} or not all(
                                isinstance(value,str) for value in args.values()):
                            raise ValueError("无效的偏好更正。")
                        history_use.correct(root,project,session,**args)
                        # Invalidate the old page. Send no material after changing revisions.
                        return self.send(200,b'{"status":"saved"}',"application/json")
                elif name=="keepalive":
                    result={"status":"ok"}
                elif name in {"direction","respond","direction_evidence","progress_list","progress_cancel"}:
                    from . import sessions
                    if args.get("as_of") or not sessions.enabled():
                        raise PermissionError("请在启用会话方向的当前视图中操作。")
                    if name=="progress_list":
                        result=sessions.sources(root,project,session)
                    elif name=="progress_cancel":
                        source=args["source_id"]
                        with lock:
                            if source in permits and permits[source]==args["offer_id"]:
                                sessions.cancel_offer(root,project,session,source,permits.pop(source))
                        result={"status":"stopped"}
                    elif name=="direction_evidence":
                        result=_direction_evidence(root,project,session,args["source_id"],args["ref"])
                    elif name=="direction":
                        result=sessions.review(root,project,session,args["source_id"],practice=args.get("practice") is True)
                        if result.get("suggestion"):
                            with lock:
                                permits[args["source_id"]]=result["suggestion"]["id"]
                    else:
                        source=args["source_id"]
                        with lock:
                            permitted=source in permits and permits[source]==args["offer_id"]
                            if permitted:
                                permits.pop(source)
                        result=(sessions.respond(root,project,session,source,args["offer_id"],args["reply"])
                                if permitted else {"status":"stopped","exercise":None})
                elif name=="decide":
                    if args.get("as_of"):
                        raise ValueError("historical views are read-only")
                    result = decide(root,project,session,args["relation_id"],args["confirm"] is True)
                elif name in {"workspace_note","workspace_link","workspace_member"}:
                    from . import workspace
                    result = workspace.edit(root,project,session,name,args)
                else:
                    if name in {"workspace","recall"}:
                        args = {**args, "_review":True}
                    if name in _READER_QUERIES:
                        with reader_handles.operation(root):
                            self.read_revision = read_access.permitted_revision(root,project,session)
                            if not self.read_revision:
                                return self.send(200,b'{"items":[],"status":"read_off"}',"application/json")
                            if name=="edition_source":
                                result=_edition_source(root,project,session,args)
                            elif name=="overview" and args=={"landing":True}:
                                result=_landing(root,project,session)
                            else:
                                result = product.tool_call(root,project,name,args,session=session)
                    else:
                        result = product.tool_call(root,project,name,args,session=session)
                    if name in {"overview","workspace"} and not args.get("as_of") and not result.get("status"):
                        from . import sessions
                        if sessions.progress_enabled():
                            result["progress_enabled"]=True
                # Serialize before the last independent check. A large reply
                # must not extend the interval between revalidation and send.
                payload=json.dumps(result,ensure_ascii=False).encode()
                if protected and self.read_revision!=read_access.permitted_revision(root,project,session):
                    self.read_revision = None
                    return self.send(200,b'{"items":[],"status":"selection_changed"}',"application/json")
                self.send(200,payload,"application/json")
            except (ValueError,KeyError,TypeError,OSError,RuntimeError) as err:
                self.send(400,json.dumps({"error":str(err)}).encode(),"application/json")

    server = ReaderServer(0, Handler)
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
