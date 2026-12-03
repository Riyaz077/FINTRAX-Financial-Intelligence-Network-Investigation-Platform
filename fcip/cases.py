"""Case lifecycle, evidence, audit trail and report generation."""
import io, json, time, csv
from . import db, service
STATUSES = ["New", "Open", "Under Investigation", "Escalated", "Awaiting Review", "Resolved", "Closed"]
TRANS = {"New": ["Open", "Closed"], "Open": ["Under Investigation", "Closed"], "Under Investigation": ["Escalated", "Awaiting Review"], "Escalated": ["Awaiting Review", "Under Investigation"],
         "Awaiting Review": ["Resolved", "Under Investigation"], "Resolved": ["Closed", "Under Investigation"], "Closed": []}
PRIORITIES = ["Critical", "High", "Medium", "Low"]
class Denied(Exception): pass
def event(cid, user, text): db.x("INSERT INTO case_events(case_id,ts,user,event) VALUES(?,?,?,?)", (cid, time.time(), user, text))
def create(ds, title, priority, user, alert_id=None):
    if priority not in PRIORITIES: raise ValueError("invalid priority")
    if alert_id:
        a = db.q("SELECT * FROM alerts WHERE id=?", (alert_id,))
        if not a: raise KeyError("alert")
        if a[0]["case_id"]: raise ValueError(f"Alert already converted to case {a[0]['case_id']}")
    cid = db.x("INSERT INTO cases(dataset_id,alert_id,title,status,priority,owner,created) VALUES(?,?,?,?,?,?,?)", (ds, alert_id, title, "New", priority, user, time.time()))
    if alert_id:
        db.x("UPDATE alerts SET case_id=?,status='Converted' WHERE id=?", (cid, alert_id)); a = a[0]
        add_evidence(cid, "alert", a["entity"], {"score": a["score"], "severity": a["severity"], "explanation": a["explanation"], "transactions": json.loads(a["evidence"])["txns"]}, user)
    event(cid, user, "Case created"); db.audit(user, "case_created", f"case {cid}"); return cid
def add_evidence(cid, kind, ref, payload, user):
    if kind not in ("alert", "account", "transaction", "graph", "note"): raise ValueError("invalid evidence kind")
    db.x("INSERT INTO evidence(case_id,kind,ref,payload,author,created) VALUES(?,?,?,?,?,?)", (cid, kind, ref, json.dumps(payload), user, time.time())); event(cid, user, f"Evidence added: {kind} {ref}")
def set_status(cid, new, user, role, resolution=None):
    c = db.q("SELECT * FROM cases WHERE id=?", (cid,))
    if not c: raise KeyError("case")
    if new not in TRANS[c[0]["status"]]: raise ValueError(f"Transition {c[0]['status']} -> {new} is not allowed")
    if new in ("Resolved", "Closed") and role == "analyst": raise Denied("Resolving or closing a case requires a senior investigator or admin (review separation).")
    if new == "Resolved" and not resolution: raise ValueError("A resolution reason is required")
    db.x("UPDATE cases SET status=?, resolved=COALESCE(?,resolved), resolution=COALESCE(?,resolution) WHERE id=?", (new, time.time() if new == "Resolved" else None, resolution, cid))
    event(cid, user, f"Status {c[0]['status']} -> {new}" + (f" ({resolution})" if resolution else "")); db.audit(user, "case_status", f"case {cid} -> {new}")
def detail(cid):
    c = db.q("SELECT * FROM cases WHERE id=?", (cid,))
    if not c: raise KeyError("case")
    ev = db.q("SELECT * FROM evidence WHERE case_id=? ORDER BY id", (cid,))
    for e in ev: e["payload"] = json.loads(e["payload"])
    return {**c[0], "evidence": ev, "events": db.q("SELECT * FROM case_events WHERE case_id=? ORDER BY id", (cid,)), "allowed_next": TRANS[c[0]["status"]]}
def report(cid, fmt, user="system"):
    d = detail(cid); ds = d["dataset_id"]; df = service.ctx(ds)["df"]; ds_row = db.q("SELECT name,version,simulated FROM datasets WHERE id=?", (ds,))[0]
    ids = {t for e in d["evidence"] if e["kind"] == "alert" for t in e["payload"]["transactions"]}; tx = df[df.txn_id.isin(ids)].sort_values("ts", na_position="last")
    db.audit(user, "report_generated", f"case {cid} {fmt}")
    if fmt == "json": return json.dumps({"case": d, "transactions": tx.where(tx.notna(), None).to_dict("records"), "dataset": ds_row}, indent=1, default=str).encode(), "application/json", f"case_{cid}.json"
    if fmt == "csv":
        s = io.StringIO(); w = csv.writer(s); w.writerow(["txn_id", "src", "dst", "amount", "ts"]); [w.writerow([r.txn_id, r.src, r.dst, r.amount, r.ts]) for r in tx.itertuples()]
        return s.getvalue().encode(), "text/csv", f"case_{cid}_transactions.csv"
    if fmt != "pdf": raise ValueError("format must be pdf, json or csv")
    from reportlab.lib.pagesizes import A4; from reportlab.lib.styles import getSampleStyleSheet; from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table; from reportlab.lib import colors
    from xml.sax.saxutils import escape as E
    st = getSampleStyleSheet(); buf = io.BytesIO(); P = lambda t, s="BodyText": Paragraph(E(str(t)), st[s]); el = [P(f"Investigation Report - Case #{cid}", "Title")]
    if ds_row["simulated"]: el.append(P("SIMULATED DATA: all records are synthetic; nothing here is confirmed fraud.", "Heading3"))
    el += [P(f"{d['title']} | Status: {d['status']} | Priority: {d['priority']} | Owner: {d['owner']} | Dataset: {ds_row['name']} v{ds_row['version']}"), Spacer(1, 8), P("Detection and risk explanation", "Heading2")]
    for e in d["evidence"]:
        if e["kind"] == "alert": el.append(P(f"Entity {e['ref']}: {e['payload']['explanation']}"))
    el.append(P("Transaction evidence", "Heading2"))
    rows = [["Txn", "From", "To", "Amount"]] + [[r.txn_id, r.src, r.dst, f"{r.amount:,.2f}"] for r in tx.head(40).itertuples()]
    t = Table(rows, repeatRows=1); t.setStyle([("GRID", (0, 0), (-1, -1), .3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]); el.append(t)
    el.append(P("Analyst notes and other evidence", "Heading2"))
    for e in d["evidence"]:
        if e["kind"] == "note": el.append(P(f"[{e['author']}] {e['payload'].get('text','')}"))
        elif e["kind"] == "graph": el.append(P(f"Saved graph around {e['ref']}: {len(e['payload']['nodes'])} accounts, {len(e['payload']['edges'])} relationships."))
    el.append(P("Case history", "Heading2")); el += [P(f"{time.strftime('%Y-%m-%d %H:%M', time.gmtime(v['ts']))} UTC - {v['user']}: {v['event']}") for v in d["events"]]
    el += [P("Resolution: " + (d["resolution"] or "not resolved")), P("Scores are heuristic and require human review; they are not fraud probabilities.")]
    SimpleDocTemplate(buf, pagesize=A4).build(el); return buf.getvalue(), "application/pdf", f"case_{cid}.pdf"
