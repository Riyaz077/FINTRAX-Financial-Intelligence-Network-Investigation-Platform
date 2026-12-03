"""Stdlib WSGI JSON API + static UI. Run: python -m fcip.server"""
import json, os, re, mimetypes, traceback, threading
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server, WSGIServer, WSGIRequestHandler
from . import db, auth, ingest, service, graph, cases, copilot, demo
STATIC = os.path.join(os.path.dirname(__file__), "static")
def demo_mode(): return os.environ.get("FCIP_DEMO_MODE") == "1"
class Err(Exception):
    def __init__(s, code, msg): s.code, s.msg = code, msg
def need(u, *roles):
    if not u: raise Err(401, "Authentication required")
    if roles and u["role"] not in roles: raise Err(403, "Insufficient role")
def app(env, start):
    path, method = env["PATH_INFO"], env["REQUEST_METHOD"]; qs = {k: v[0] for k, v in parse_qs(env.get("QUERY_STRING", "")).items()}
    try:
        if not path.startswith("/api/"): return static(path, start)
        n = int(env.get("CONTENT_LENGTH") or 0)
        if n > ingest.MAX_BYTES + 1024: raise Err(413, "Payload too large")
        raw = env["wsgi.input"].read(n) if n else b""; h = env.get("HTTP_AUTHORIZATION", ""); user = auth.verify(h[7:]) if h.startswith("Bearer ") else None
        if user is None and demo_mode(): user = {"user": "guest", "role": "senior_investigator", "demo": True}
        body = lambda: json.loads(raw or b"{}")
        out = route(method, path, qs, raw, body, user, env)
        if isinstance(out, tuple): start("200 OK", [("Content-Type", out[1]), ("Content-Disposition", f'attachment; filename="{out[2]}"')]); return [out[0]]
        start("200 OK", [("Content-Type", "application/json")]); return [json.dumps(out, default=str).encode()]
    except Err as e: code, msg = e.code, e.msg
    except cases.Denied as e: code, msg = 403, str(e)
    except KeyError as e: code, msg = 404, f"Not found: {e}"
    except (ValueError, json.JSONDecodeError) as e: code, msg = 400, str(e)
    except Exception: traceback.print_exc(); code, msg = 500, "Internal error"
    start(f"{code} ERR", [("Content-Type", "application/json")]); return [json.dumps({"error": msg}).encode()]
def static(path, start):
    p = os.path.normpath(os.path.join(STATIC, "index.html" if path in ("/", "") else path.lstrip("/")))
    if not p.startswith(STATIC) or not os.path.isfile(p): start("404 NF", [("Content-Type", "application/json")]); return [b'{"error": "not found"}']
    start("200 OK", [("Content-Type", mimetypes.guess_type(p)[0] or "text/plain")]); return [open(p, "rb").read()]
def dsid(qs, user):
    need(user)
    if "dataset" in qs: return int(qs["dataset"])
    r = db.q("SELECT id FROM datasets ORDER BY id DESC LIMIT 1")
    if not r: raise ValueError("No dataset loaded yet")
    return r[0]["id"]
def route(m, p, qs, raw, body, u, env):
    if (m, p) == ("POST", "/api/login"):
        b = body(); t = auth.login(b.get("username", ""), b.get("password", ""))
        if not t: raise Err(401, "Invalid credentials")
        return {"token": t, "user": auth.verify(t)}
    if (m, p) == ("GET", "/api/me"): need(u); return u
    if (m, p) == ("GET", "/api/datasets"):
        need(u); rows = db.q("SELECT * FROM datasets ORDER BY id DESC")
        for r in rows:
            for k in ("mapping", "capabilities", "warnings"): r[k] = json.loads(r[k])
        return rows
    if demo_mode() and (m, p) in (("POST", "/api/upload"), ("POST", "/api/demo")): raise Err(403, "Uploads are disabled in the public demo; sample data is preloaded.")
    if (m, p) == ("POST", "/api/upload"):
        need(u); mp = json.loads(env["HTTP_X_MAPPING"]) if env.get("HTTP_X_MAPPING") else None
        return ingest.ingest(os.path.basename(env.get("HTTP_X_FILENAME", "upload.csv")), raw, mp, u["user"])
    if (m, p) == ("POST", "/api/demo"): need(u); return ingest.ingest("synthetic_demo.csv", demo.generate().encode(), None, u["user"], simulated=True)
    if (m, p) == ("GET", "/api/rejects"): return db.q("SELECT row_no,reason,raw FROM rejects WHERE dataset_id=? LIMIT 200", (dsid(qs, u),))
    ds = None
    if p in ("/api/kpis", "/api/detect", "/api/alerts", "/api/graph", "/api/communities", "/api/trace", "/api/copilot", "/api/top"): ds = dsid(qs, u)
    if p == "/api/kpis": return service.kpis(ds)
    if p == "/api/detect" and m == "POST": return service.run_detection(ds, body().get("params"), u["user"])
    if p == "/api/alerts":
        rows = db.q("SELECT id,entity,score,severity,rules,explanation,status,case_id FROM alerts WHERE dataset_id=? ORDER BY score DESC LIMIT 500", (ds,))
        for r in rows: r["rules"] = json.loads(r["rules"])
        return rows
    if p == "/api/graph":
        g = service.ctx(ds)["g"]; node = qs.get("node")
        if not node:
            t = db.q("SELECT entity FROM alerts WHERE dataset_id=? ORDER BY score DESC LIMIT 1", (ds,)); node = t[0]["entity"] if t else next(iter(g), None)
        if node is None: raise ValueError("Graph is empty")
        return graph.neighborhood(g, node, min(int(qs.get("hops", 1)), 3), service.alert_scores(ds))
    if p == "/api/communities": return graph.communities(service.ctx(ds)["g"], service.alert_scores(ds))[:50]
    if p == "/api/trace": return graph.trace(service.ctx(ds)["g"], qs.get("src", ""), qs.get("dst", ""))
    if p == "/api/copilot": return copilot.ask(ds, body().get("question", ""))
    if (mm := re.fullmatch(r"/api/account/(.+)", p)): return service.account(dsid(qs, u), mm.group(1))
    if (mm := re.fullmatch(r"/api/alerts/(\d+)/(ack|dismiss|case)", p)) and m == "POST":
        need(u); a = int(mm.group(1)); b = body()
        if mm.group(2) == "case":
            al = db.q("SELECT * FROM alerts WHERE id=?", (a,))
            if not al: raise KeyError("alert")
            return {"case_id": cases.create(al[0]["dataset_id"], b.get("title") or f"Investigate {al[0]['entity']}", b.get("priority", "High"), u["user"], a)}
        db.x("UPDATE alerts SET status=? WHERE id=?", ("Acknowledged" if mm.group(2) == "ack" else "Dismissed", a)); db.audit(u["user"], f"alert_{mm.group(2)}", a); return {"ok": True}
    if (m, p) == ("GET", "/api/cases"): need(u); return db.q("SELECT * FROM cases ORDER BY id DESC")
    if (m, p) == ("POST", "/api/cases"): need(u); b = body(); return {"case_id": cases.create(int(b["dataset_id"]), b["title"], b.get("priority", "Medium"), u["user"])}
    if (mm := re.fullmatch(r"/api/cases/(\d+)(?:/(evidence|status|report))?", p)):
        need(u); cid = int(mm.group(1)); act = mm.group(2)
        if act is None: return cases.detail(cid)
        if act == "evidence": b = body(); cases.add_evidence(cid, b["kind"], str(b.get("ref", "")), b.get("payload", {}), u["user"]); return {"ok": True}
        if act == "status": b = body(); cases.set_status(cid, b["status"], u["user"], u["role"], b.get("resolution")); return {"ok": True}
        return cases.report(cid, qs.get("format", "pdf"), u["user"])
    if (m, p) == ("GET", "/api/audit"): need(u, "admin"); return db.q("SELECT * FROM audit ORDER BY id DESC LIMIT 300")
    raise Err(404, "Unknown route")
class Srv(ThreadingMixIn, WSGIServer): daemon_threads = True
class Quiet(WSGIRequestHandler):
    def log_message(self, *a): pass
def main(host=None, port=int(os.environ.get("PORT", 8000))):
    host = host or os.environ.get("FCIP_HOST", "127.0.0.1"); db.init(); auth.bootstrap()
    if demo_mode() and not db.q("SELECT 1 FROM datasets"):
        d = ingest.ingest("synthetic_demo.csv", demo.generate().encode(), simulated=True); service.run_detection(d["id"]); print("Demo mode: synthetic data loaded and analysed.")
    print(f"Financial Crime Intelligence Platform on http://{host}:{port}")
    make_server(host, port, app, server_class=Srv, handler_class=Quiet).serve_forever()
if __name__ == "__main__": main()
